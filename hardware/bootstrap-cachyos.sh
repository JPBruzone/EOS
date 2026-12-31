#!/usr/bin/env bash
set -euo pipefail

mode="${1:---plan}"
key=F3B607488DB35A47
# https://wiki.cachyos.org/cachyos_basic/download/
fingerprint=882DCFE48E2051D48E2562ABF3B607488DB35A47

packages=(
  "https://mirror.cachyos.org/repo/x86_64/cachyos/cachyos-keyring-20240331-1-any.pkg.tar.zst"
  "https://mirror.cachyos.org/repo/x86_64/cachyos/cachyos-mirrorlist-27-1-any.pkg.tar.zst"
  "https://mirror.cachyos.org/repo/x86_64/cachyos/cachyos-v3-mirrorlist-27-1-any.pkg.tar.zst"
  "https://mirror.cachyos.org/repo/x86_64/cachyos/cachyos-v4-mirrorlist-27-1-any.pkg.tar.zst"
)

if [[ "$mode" == "--plan" ]]; then
  echo "Clave oficial documentada: $fingerprint"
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

key_fingerprint() {
  sudo pacman-key --export "$key" 2>/dev/null |
    gpg --batch --show-keys --with-colons --fingerprint 2>/dev/null |
    awk -F: '$1 == "fpr" {print $10; exit}'
}

if [[ "$(key_fingerprint)" != "$fingerprint" ]]; then
  for server in hkps://keyserver.ubuntu.com hkps://keys.openpgp.org hkps://pgp.mit.edu; do
    for attempt in 1 2; do
      if sudo pacman-key --recv-keys "$key" --keyserver "$server" &&
         [[ "$(key_fingerprint)" == "$fingerprint" ]]; then
        break 2
      fi
      echo "Key fetch failed ($server, attempt $attempt)." >&2
    done
  done
fi
if [[ "$(key_fingerprint)" != "$fingerprint" ]]; then
  echo "CachyOS key fingerprint mismatch or unavailable. Expected $fingerprint" >&2
  echo "Check the network and official CachyOS fingerprint; do not bypass signature checks." >&2
  exit 1
fi

sudo pacman-key --lsign-key "$key"
root="$HOME/.cache/eos/bootstrap"
mkdir -p "$root"
downloads="$(mktemp -d "$root/packages-XXXXXXXX")"
trap 'rm -rf -- "$downloads"' EXIT
verified=()
for url in "${packages[@]}"; do
  file="$downloads/${url##*/}"
  curl --fail --location --retry 3 --output "$file" "$url"
  curl --fail --location --retry 3 --output "$file.sig" "$url.sig"
  sudo pacman-key --verify "$file.sig" "$file" || {
    echo "Signature verification failed: $url" >&2
    exit 1
  }
  read -r name version < <(pacman -Qp "$file")
  if current="$(pacman -Q "$name" 2>/dev/null)"; then
    current_version="${current#* }"
    if (( $(vercmp "$current_version" "$version") >= 0 )); then
      echo "$name $current_version already installed; avoiding downgrade."
      continue
    fi
  fi
  verified+=("$file")
done
if ((${#verified[@]})); then
  sudo pacman -U -- "${verified[@]}"
fi

echo "Keyring and mirrorlists installed."
echo "Repository configuration has not been changed."
