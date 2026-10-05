#!/bin/sh
# Bootstrap this repo with chezmoi.
#
# Coder workspaces and GitHub Codespaces run this automatically after cloning
# (`coder dotfiles <url>` looks for install.sh). On a new Linux server:
#   git clone https://github.com/duffpop/dotfiles ~/.local/share/chezmoi
#   ~/.local/share/chezmoi/install.sh
set -eu

repo=$(cd "$(dirname "$0")" && pwd -P)
bin="$HOME/.local/bin"
export PATH="$bin:$PATH"

if ! command -v chezmoi >/dev/null 2>&1; then
  if command -v curl >/dev/null 2>&1; then
    sh -c "$(curl -fsSL https://get.chezmoi.io)" -- -b "$bin"
  else
    sh -c "$(wget -qO- https://get.chezmoi.io)" -- -b "$bin"
  fi
fi

set -- init --apply --source "$repo"
# Unattended (Coder/Codespaces): take default answers and replace the image's
# stock dotfiles (e.g. ~/.bashrc) without asking.
if [ ! -t 0 ]; then
  set -- "$@" --no-tty --promptDefaults --force
fi
exec chezmoi "$@"
