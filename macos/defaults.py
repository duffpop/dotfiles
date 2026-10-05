#!/usr/bin/env python3
"""Sync a curated set of macOS `defaults` keys with this repo.

The source of truth is `defaults.conf` next to this script:

    # comment
    [com.apple.dock]                  # a defaults domain
    autohide = true                   # value is JSON: true/false, 36, 0.3, "str", {...}, [...]
    "key with spaces" = "value"       # keys with odd characters are JSON-quoted
    persistent-apps = @plist          # value lives in plists/<domain>/<key>.plist

    [currentHost NSGlobalDomain]      # same as `defaults -currentHost ...`

JSON keeps types apart: `1` is an integer, `1.0` a real, `true` a boolean.
Values that JSON can't hold (data, dates) or that are large live in a
sidecar plist so they keep full fidelity and diff line-by-line.

Commands:
    apply [-n]          write repo values that differ from the system
    status              show keys where system and repo disagree (exit 1 on drift)
    capture             copy system values into the repo (the "sync upstream" step)
    add DOMAIN KEY...   start tracking keys with their current values
                        (--current-host for -currentHost domains)
    discover            snapshot every domain, wait while you change settings,
                        then print (and optionally track) what changed

Only the Python standard library is used; /usr/bin/python3 (3.9) is enough.
"""

import argparse
import json
import os
import plistlib
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.join(HERE, "defaults.conf")
PLISTS = os.path.join(HERE, "plists")

SIDECAR = "@plist"
INLINE_LIMIT = 100  # longer JSON values go to a sidecar plist
BARE_KEY = re.compile(r"^[A-Za-z0-9_.\-]+$")
SECTION = re.compile(r"^\[(?:(currentHost)\s+)?([^\]\s]+)\]\s*(#.*)?$")

# Processes that cache their preferences and must restart to pick up writes.
RESTART = {
    "com.apple.dock": "Dock",
    "com.apple.WindowManager": "Dock",
    "com.apple.finder": "Finder",
    "com.apple.screencapture": "SystemUIServer",
    "com.apple.menuextra.clock": "ControlCenter",
    "com.apple.controlcenter": "ControlCenter",
}
ACTIVATE = (
    "/System/Library/PrivateFrameworks/SystemAdministration.framework"
    "/Resources/activateSettings"
)

# Keys that change on their own; hidden from `discover` output.
NOISE = re.compile(
    r"(date|time|stamp|heartbeat|analytics|count|uuid|window ?frame|location"
    r"|position|recent|history|cache|lastused|last[A-Z_ ]|version|session)",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# reading / writing the system


def _defaults(host):
    return ["defaults", "-currentHost"] if host else ["defaults"]


def export(domain, host=False):
    """Return the domain as a dict, or {} if it doesn't exist."""
    r = subprocess.run(_defaults(host) + ["export", domain, "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        return {}
    try:
        return plistlib.loads(r.stdout)
    except ValueError:
        # Some apps store year-0 dates that plistlib rejects.
        fixed = re.sub(rb"<date>0000-", b"<date>0001-", r.stdout)
        try:
            return plistlib.loads(fixed)
        except Exception:
            return {}


def fragment(value):
    """Serialize a value as the plist XML fragment `defaults write` accepts."""
    xml = plistlib.dumps(value, fmt=plistlib.FMT_XML).decode()
    start = xml.index("<plist version=\"1.0\">") + len("<plist version=\"1.0\">")
    return xml[start : xml.rindex("</plist>")].strip()


def write(domain, host, key, value):
    r = subprocess.run(
        _defaults(host) + ["write", domain, key, fragment(value)],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        hint = ""
        if "universalaccess" in domain or "Accessibility" in domain:
            hint = " (grant your terminal Full Disk Access to write accessibility settings)"
        raise RuntimeError(f"defaults write {domain} {key} failed: {r.stderr.strip()}{hint}")


def same(a, b):
    """Equality that keeps bool, int and float distinct (True != 1 != 1.0)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


# --------------------------------------------------------------------------
# the conf file


class Entry:
    def __init__(self, lineno, domain, host, key, value, sidecar, comment):
        self.lineno = lineno
        self.domain = domain
        self.host = host
        self.key = key
        self.value = value
        self.sidecar = sidecar
        self.comment = comment

    @property
    def label(self):
        return f"{'currentHost ' if self.host else ''}{self.domain} {self.key}"


def sidecar_path(domain, host, key):
    folder = f"currentHost.{domain}" if host else domain
    return os.path.join(PLISTS, folder, key.replace("/", "_") + ".plist")


def read_sidecar(path):
    with open(path, "rb") as f:
        return plistlib.load(f)


def write_sidecar(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        plistlib.dump(value, f, sort_keys=True)


def jsonable(value):
    if isinstance(value, (bool, int, float, str)):
        return True
    if isinstance(value, list):
        return all(jsonable(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and jsonable(v) for k, v in value.items())
    return False


def render_key(key):
    return key if BARE_KEY.match(key) else json.dumps(key, ensure_ascii=False)


def render_value(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def parse(lines):
    entries = []
    domain, host = None, False
    decoder = json.JSONDecoder()
    for i, raw in enumerate(lines):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = SECTION.match(line)
        if m:
            host, domain = bool(m.group(1)), m.group(2)
            continue
        if domain is None:
            sys.exit(f"defaults.conf:{i + 1}: key outside of a [domain] section")
        if line.startswith('"'):
            key, end = decoder.raw_decode(line)
            rest = line[end:].lstrip()
        else:
            key, _, rest = line.partition("=")
            key = key.strip()
            rest = "=" + rest
        if not rest.startswith("="):
            sys.exit(f"defaults.conf:{i + 1}: expected `key = value`")
        rest = rest[1:].strip()
        if rest.startswith(SIDECAR):
            value, sidecar, tail = None, True, rest[len(SIDECAR) :].strip()
        else:
            try:
                value, end = decoder.raw_decode(rest)
            except json.JSONDecodeError as e:
                sys.exit(f"defaults.conf:{i + 1}: bad value: {e}")
            sidecar, tail = False, rest[end:].strip()
        if tail and not tail.startswith("#"):
            sys.exit(f"defaults.conf:{i + 1}: unexpected text after value: {tail}")
        e = Entry(i, domain, host, key, value, sidecar, tail)
        if sidecar:
            path = sidecar_path(domain, host, key)
            if not os.path.exists(path):
                sys.exit(f"defaults.conf:{i + 1}: missing sidecar {os.path.relpath(path, HERE)}")
            e.value = read_sidecar(path)
        entries.append(e)
    return entries


def format_line(key, value, sidecar, comment):
    rhs = SIDECAR if sidecar else render_value(value)
    line = f"{render_key(key)} = {rhs}"
    return f"{line}  {comment}\n" if comment else line + "\n"


def load():
    with open(CONF, encoding="utf-8") as f:
        lines = f.readlines()
    return lines, parse(lines)


def save(lines):
    with open(CONF, "w", encoding="utf-8") as f:
        f.writelines(lines)


class System:
    """Caches domain exports for one run."""

    def __init__(self):
        self.cache = {}

    def domain(self, domain, host):
        k = (domain, host)
        if k not in self.cache:
            self.cache[k] = export(domain, host)
        return self.cache[k]

    def get(self, e):
        return self.domain(e.domain, e.host).get(e.key, _MISSING)


_MISSING = object()


# --------------------------------------------------------------------------
# commands


def show(value):
    if value is _MISSING:
        return "(unset)"
    s = render_value(value) if jsonable(value) else repr(value)
    return s if len(s) <= 80 else s[:77] + "..."


def cmd_status(_args):
    _, entries = load()
    sysv = System()
    drift = 0
    for e in entries:
        cur = sysv.get(e)
        if not same(cur, e.value):
            drift += 1
            print(f"{e.label}\n    repo:   {show(e.value)}\n    system: {show(cur)}")
    if drift:
        print(f"\n{drift} key(s) differ. `apply` pushes repo -> system, `capture` pulls system -> repo.")
        return 1
    print(f"In sync ({len(entries)} keys).")
    return 0


def cmd_apply(args):
    _, entries = load()
    sysv = System()
    changed_domains = set()
    failures = 0
    pending = 0
    for e in entries:
        if same(sysv.get(e), e.value):
            continue
        pending += 1
        print(f"{'would set' if args.dry_run else 'set'} {e.label} = {show(e.value)}")
        if args.dry_run:
            continue
        try:
            write(e.domain, e.host, e.key, e.value)
            changed_domains.add(e.domain)
        except RuntimeError as err:
            failures += 1
            print(f"  ! {err}", file=sys.stderr)
    if changed_domains:
        if os.path.exists(ACTIVATE):
            subprocess.run([ACTIVATE, "-u"], capture_output=True)
        for proc in sorted({RESTART[d] for d in changed_domains if d in RESTART}):
            subprocess.run(["killall", proc], capture_output=True)
        print("Some settings (keyboard, accessibility) may need a logout to fully apply.")
    elif not pending:
        print("Nothing to apply.")
    return 1 if failures else 0


def cmd_capture(_args):
    lines, entries = load()
    sysv = System()
    updated = 0
    for e in entries:
        cur = sysv.get(e)
        if cur is _MISSING:
            print(f"skip {e.label}: unset on this Mac (system default); repo value kept")
            continue
        if same(cur, e.value):
            continue
        print(f"capture {e.label}: {show(e.value)} -> {show(cur)}")
        updated += 1
        if e.sidecar:
            write_sidecar(sidecar_path(e.domain, e.host, e.key), cur)
            continue
        if not jsonable(cur):
            write_sidecar(sidecar_path(e.domain, e.host, e.key), cur)
        lines[e.lineno] = format_line(e.key, cur, not jsonable(cur), e.comment)
    if updated:
        save(lines)
        print(f"\nUpdated {updated} key(s). Review with `git diff`, then commit.")
    else:
        print("Repo already matches this Mac.")
    return 0


def track(lines, entries, domain, host, items):
    """Add or update (key, value) pairs under a section; returns the new lines."""
    by_key = {(e.domain, e.host, e.key): e for e in entries}
    appended = []
    for key, value in items:
        sidecar = not jsonable(value) or len(render_value(value)) > INLINE_LIMIT
        if sidecar:
            write_sidecar(sidecar_path(domain, host, key), value)
        existing = by_key.get((domain, host, key))
        if existing:
            lines[existing.lineno] = format_line(key, value, sidecar, existing.comment)
        else:
            appended.append(format_line(key, value, sidecar, ""))
    if not appended:
        return lines
    header = f"[{'currentHost ' if host else ''}{domain}]"
    # insert after the last entry of an existing section, else start a new one
    last = None
    for e in entries:
        if e.domain == domain and e.host == host:
            last = e.lineno
    if last is None:
        if lines and lines[-1].strip():
            lines.append("\n")
        return lines + [header + "\n"] + appended
    return lines[: last + 1] + appended + lines[last + 1 :]


def cmd_add(args):
    lines, entries = load()
    current = export(args.domain, args.current_host)
    items = []
    for key in args.keys:
        if key not in current:
            sys.exit(f"{args.domain} has no key {key!r} on this Mac")
        items.append((key, current[key]))
        print(f"track {'currentHost ' if args.current_host else ''}{args.domain} {key} = {show(current[key])}")
    save(track(lines, entries, args.domain, args.current_host, items))
    return 0


def all_domains(host):
    r = subprocess.run(_defaults(host) + ["domains"], capture_output=True, text=True)
    names = [d.strip() for d in r.stdout.split(",") if d.strip()]
    return ["NSGlobalDomain"] + names


def snapshot():
    snap = {}
    for host in (False, True):
        for d in all_domains(host):
            snap[(d, host)] = export(d, host)
    return snap


def cmd_discover(args):
    print("Taking snapshot of all preference domains...", flush=True)
    before = snapshot()
    input("Now change the settings you care about (System Settings, apps), then press Enter. ")
    after = snapshot()
    found = []
    hidden = 0
    for (domain, host), new in sorted(after.items()):
        old = before.get((domain, host), {})
        for key in sorted(set(old) | set(new)):
            if key in new and key in old and same(old[key], new[key]):
                continue
            if NOISE.search(key) and not args.all:
                hidden += 1
                continue
            found.append((domain, host, key, old.get(key, _MISSING), new.get(key, _MISSING)))
    if not found:
        print("No changes detected" + (f" ({hidden} noisy keys hidden; rerun with --all)" if hidden else "."))
        return 0
    for i, (domain, host, key, old, new) in enumerate(found, 1):
        print(f"{i:>3}. [{'currentHost ' if host else ''}{domain}] {render_key(key)}: {show(old)} -> {show(new)}")
    if hidden:
        print(f"     ({hidden} noisy keys hidden; rerun with --all to see them)")
    pick = input("Track which? (e.g. `1 3`, `all`, Enter for none) ").strip()
    if not pick:
        return 0
    chosen = found if pick == "all" else [found[int(n) - 1] for n in pick.split()]
    lines, entries = load()
    groups = {}
    for domain, host, key, _old, new in chosen:
        if new is _MISSING:
            print(f"skip {domain} {key}: deleted (back to default); remove it from defaults.conf by hand if tracked")
            continue
        groups.setdefault((domain, host), []).append((key, new))
    for (domain, host), items in groups.items():
        lines = track(lines, entries, domain, host, items)
        save(lines)
        lines, entries = load()
    print("Added. Review defaults.conf (add a comment saying what each key does), then commit.")
    return 0


def main():
    if sys.platform != "darwin":
        sys.exit("macOS only")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("apply", help="write repo values to the system")
    a.add_argument("-n", "--dry-run", action="store_true")
    a.set_defaults(fn=cmd_apply)
    sub.add_parser("status", help="show drift").set_defaults(fn=cmd_status)
    sub.add_parser("capture", help="copy system values into the repo").set_defaults(fn=cmd_capture)
    a = sub.add_parser("add", help="track keys with their current values")
    a.add_argument("--current-host", action="store_true")
    a.add_argument("domain")
    a.add_argument("keys", nargs="+")
    a.set_defaults(fn=cmd_add)
    a = sub.add_parser("discover", help="find keys changed by a settings toggle")
    a.add_argument("--all", action="store_true", help="include noisy keys")
    a.set_defaults(fn=cmd_discover)
    args = p.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
