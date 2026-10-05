# dotfiles

Managed with [chezmoi](https://chezmoi.io): one static binary, no Nix. It runs
on macOS (work and personal), Linux servers, and Coder workspaces.

```
.chezmoiroot          -> "home": chezmoi's source state lives in home/
home/                 files that end up in ~ (dot_config/... = ~/.config/...)
  .chezmoi.toml.tmpl  per-machine answers: machine = personal|work, coder = bool
  .chezmoidata/       packages.yaml (Homebrew layers)
  .chezmoiscripts/    brew bundle, fisher, mise/terminfo (Linux), macOS defaults
  .chezmoitemplates/  Brewfile
macos/defaults.conf   tracked macOS preferences (+ plists/ for big values)
macos/defaults.py     apply / capture / status / add / discover
macos/karabiner/      ~/.config/karabiner is a symlink to this directory
linux/                Ghostty terminfo for remote hosts
install.sh            bootstrap used by Coder / Codespaces / new servers
.zed/ .vscode/        language mappings for dot_*/*.tmpl names (Neovim: chezmoi.vim)
```

chezmoi runs in **symlink mode**: plain files in `~` are symlinks into this
repo, so when Ghostty, Zed, btop, lazy.nvim or fisher change their config, the
change shows up in `git diff` right away. Only templates, private files
(`~/.ssh/config`) and executables are copied.

## Day to day: `dot`

`~/.local/bin/dot` wraps chezmoi:

| command | what it does |
| --- | --- |
| `dot` | what's changed: files, repo, macOS defaults drift, Homebrew packages not in `packages.yaml` |
| `dot save [msg]` | pull local changes into the repo (`chezmoi re-add` + `defaults capture`), commit, push |
| `dot sync [msg]` | `save`, then pull from GitHub and apply (`chezmoi update`), then push |
| `dot defaults …` | macOS defaults tool (see below) |
| `dot <other>` | passed to chezmoi: `dot diff`, `dot apply`, `dot add ~/.config/foo`, `dot cd`, `dot edit ~/.ssh/config` |

Typical loop: change something (a config file, a System Settings toggle),
then run `dot save "what changed"`. On the other machines, run `dot sync`.

Start tracking a new config file: `dot add ~/.config/tool/config.toml`. It
becomes a symlink on the next `dot apply`.

## macOS defaults

`macos/defaults.conf` lists the preferences to keep in sync: accessibility
(Increase Contrast, Reduce Motion, pointer colours), appearance and colours
(auto light/dark, accent, highlight, Liquid Glass tint), keyboard (repeat
rate, press-and-hold, Tab focus, Globe key), every trackpad gesture, system
keyboard shortcuts (`AppleSymbolicHotKeys`), input sources, Dock, Mission
Control/tiling, Finder, screenshots, menu bar clock and Control Centre items,
and Siri.

`chezmoi apply` runs `defaults.py apply` whenever the file changes. Only the
listed keys are touched.

```sh
dot defaults status      # keys where this Mac differs from the repo
dot defaults capture     # this Mac -> repo (the "sync upstream" step; dot save runs it)
dot defaults apply -n    # repo -> this Mac, dry run
dot defaults discover    # snapshot, change settings in System Settings, press Enter:
                         # prints the keys that changed and offers to track them
dot defaults add com.lwouis.alt-tab-macos holdShortcut   # track specific keys
```

To find the key behind a System Settings toggle, run `dot defaults discover`,
flip the toggle, press Enter, and pick the keys from the list. Add a comment in
`defaults.conf` saying what each key does.

Format: `[domain]` or `[currentHost domain]` sections, then `key = <JSON>`.
JSON keeps types apart (`1` integer, `1.0` real, `true` boolean). `@plist`
means the value lives in `plists/<domain>/<key>.plist`. That's used for
dictionaries, arrays, data and dates, and it diffs line by line.

Writing accessibility keys may require Full Disk Access for your terminal.
Some keyboard and accessibility changes only show up after you log out.

## Packages

- **macOS**: `home/.chezmoidata/packages.yaml` renders
  `~/.config/homebrew/Brewfile`. Every Mac gets `common` plus its machine layer
  (`personal` or `work`). When the Brewfile changes, apply runs
  `brew bundle install --no-upgrade`, which installs what's missing and never
  upgrades or removes anything. `dot` lists installed packages that aren't
  in the file.
- **Linux / Coder**: `~/.config/mise/conf.d/linux.toml` lists CLI tools (fish,
  starship, fzf, ripgrep, …). mise installs them into `~/.local/share/mise`,
  so no root is needed. When passwordless sudo exists (Coder images),
  curl/git/xz also come from apt/dnf. Interactive bash hands off to fish
  (`~/.bashrc`), so `chsh` isn't needed. Set `DOTFILES_NO_FISH=1` in
  `~/.bashrc.local` to opt out.
- **fish plugins**: `~/.config/fish/fish_plugins` (fisher). Apply runs
  `fisher update` when the file changes. Plugin files aren't committed.

## New machine

**Mac**

```sh
sh -c "$(curl -fsLS get.chezmoi.io)" -- -b ~/.local/bin init --apply duffpop
```

It asks for the machine type (personal/work) once. It installs Homebrew if
needed, then the Brewfile, fish plugins and macOS defaults. Afterwards:
`brew` provides chezmoi, and `~/.local/bin/chezmoi` can be deleted.

**Linux server**

```sh
git clone https://github.com/duffpop/dotfiles ~/.local/share/chezmoi
~/.local/share/chezmoi/install.sh
```

**Coder workspace**: set **Dotfiles URL** to
`https://github.com/duffpop/dotfiles` when you create the workspace. That
needs a template with the
[dotfiles module](https://registry.coder.com/modules/coder/dotfiles).
Otherwise, put `coder dotfiles -y https://github.com/duffpop/dotfiles` in
`~/personalize`. Coder clones the repo and runs `install.sh` on every start.
It detects Coder (`CODER=true`), sets `machine = work`, takes defaults
without prompting, and installs everything above. Git identity and auth
come from Coder (`GIT_AUTHOR_*`, `GIT_ASKPASS`) and override `~/.gitconfig`.

## 1Password

- SSH: `~/.ssh/config` points `IdentityAgent` at the 1Password agent.
  `~/.1password/agent.sock` is a managed symlink to the agent socket, and fish
  exports it as `SSH_AUTH_SOCK` on macOS only. On Linux/Coder the forwarded
  agent is left alone (`ssh -A host`, or `coder ssh -A ws`). The keys offered
  are listed in `~/.config/1Password/ssh/agent.toml`.
- Secrets: never commit them (the repo is public). Make the file a template
  (`dot chattr +template ~/.config/foo`) and read the value at apply time
  with the 1Password CLI (`op`, installed by the Brewfile):

  ```
  {{- if not .coder }}
  token = {{ onepasswordRead "op://Private/Foo/credential" | quote }}
  {{- end }}
  ```

## Machine-local overrides (not in the repo)

`~/.gitconfig.local` (e.g. work email or signing key), `~/.config/fish/local.fish`,
`~/.bashrc.local`, `~/.ssh/config.d/*` (e.g.
`coder config-ssh --ssh-config-file ~/.ssh/config.d/coder`).

## Not managed (on purpose)

- **Raycast**: use Raycast cloud sync, or Settings → Advanced → Export.
- **Text replacements**: iCloud syncs them, and they contain an address and a
  phone number.
- **Dock pinned apps, display arrangement, Spaces**: these are
  machine-specific bookmarks and IDs.
- **Keyboard modifier remaps**: stored per keyboard; Karabiner covers this.
- **Third-party app preferences** (AltTab, Homerow, Rectangle Pro,
  BetterDisplay, Thaw, Shottr): add keys you care about with
  `dot defaults discover`.
- **iTerm2 prefs, `~/.config/themes`, generated fish completions,
  home-network tool configs** (unifly, sniffnet, whosthere, spotify-player).
