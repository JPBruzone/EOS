#!/usr/bin/env bash
set -euo pipefail
if [[ ${EUID} -eq 0 ]]; then echo 'Ejecutá este script como usuario normal, no como root.' >&2; exit 1; fi
repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo 'Instalando los componentes gráficos esenciales...'
sudo pacman -S --needed hyprland mesa foot fuzzel xorg-xwayland xdg-desktop-portal-hyprland xdg-desktop-portal-gtk polkit noto-fonts
mkdir -p "$HOME/.config/hypr"
if [[ -e "$HOME/.config/hypr/hyprland.conf" ]]; then
  backup="$HOME/.config/hypr/hyprland.conf.backup.$(date +%Y%m%d-%H%M%S)"
  cp "$HOME/.config/hypr/hyprland.conf" "$backup"
  echo "Configuración anterior guardada en $backup"
fi
install -m 644 "$repo_dir/config/hypr/hyprland.conf" "$HOME/.config/hypr/hyprland.conf"
echo 'Listo. Desde la terminal de texto ejecutá: start-hyprland'
