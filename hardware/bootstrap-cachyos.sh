#!/usr/bin/env bash
set -euo pipefail

mode="${1:---plan}"

packages=(
  "https://mirror.cachyos.org/repo/x86_64/cachyos/cachyos-keyring-20240331-1-any.pkg.tar.zst"
  "https://mirror.cachyos.org/repo/x86_64/cachyos/cachyos-mirrorlist-27-1-any.pkg.tar.zst"
  "https://mirror.cachyos.org/repo/x86_64/cachyos/cachyos-v3-mirrorlist-27-1-any.pkg.tar.zst"
  "https://mirror.cachyos.org/repo/x86_64/cachyos/cachyos-v4-mirrorlist-27-1-any.pkg.tar.zst"
)

if [[ "$mode" == "--plan" ]]; then
  echo "Clave oficial documentada: F3B607488DB35A47"
  printf 'Package: %s\n' "${packages[@]}"
  echo "No system changes."
  exit 0
fi

[[ "$mode" == "--apply" ]] || {
  echo "Usage: $0 [--plan|--apply]" >&2
  exit 2
}

if (( EUID == 0 )); then
  echo "Run as your regular user." >&2
  exit 1
fi

repos="$(pacman-conf --repo-list)"
if grep -q '^cachyos' <<< "$repos"; then
  echo "CachyOS repositories already configured. Skipping."
  exit 0
fi

echo "This installs the CachyOS keyring and mirrorlists."
read -r -p 'Type INSTALL to continue: ' answer
[[ "$answer" == INSTALL ]] || exit 1

sudo pacman-key --recv-keys F3B607488DB35A47 --keyserver keyserver.ubuntu.com
sudo pacman-key --lsign-key F3B607488DB35A47
sudo pacman -U "${packages[@]}"

echo "Keyring and mirrorlists installed."
echo "Repository configuration has not been changed."
