#!/usr/bin/env bash
# One shortcut per row, grouped by purpose in a small floating terminal.
set -euo pipefail

menu_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
printf '\033[?25l'
trap 'printf "\033[?25h"' EXIT
if [[ -S ${SWAYSOCK:-/dev/null} || -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]]; then
  menu_pid=$BASHPID
  python3 "$menu_dir/close-on-blur.py" eos-shortcuts-menu "$menu_pid" &
  watcher=$!
  trap 'kill "$watcher" 2>/dev/null || :; printf "\033[?25h"' EXIT
fi

printf '\033[2J\033[H\033[1;37m%28s\033[0m\n\n' 'ATAJOS'
if [[ -n ${SWAYSOCK:-} ]]; then
  cat <<'EOF'
  APLICACIONES
  Super + Enter             Terminal
  Super + Espacio           Lanzador
  Super + K                 Atajos
  Super + Esc               Energía
  Super + Shift + B         Navegador
  Super + Shift + Y         YouTFast
  Super + Shift + F         Archivos

  VENTANAS Y ESCRITORIOS
  Super + Q                 Cerrar
  Super + F                 Pantalla completa
  Super + Alt + F           Ajustar terminal
  Super + flechas           Enfocar
  Super + 1–0               Escritorios
  Super + Shift + 1–0       Mover a escritorio

  HERRAMIENTAS
  Ctrl + Super + S          Ajustes
  Ctrl + Super + W          Red
  Ctrl + Super + B          Bluetooth
  Ctrl + Super + M          Pantalla
  Ctrl + Super + A          Audio
  Ctrl + Super + P          Energía
  Super + Shift + T         btop
  Print                    Captura
  Super + S                Captura de región
  Shift + Print            Captura de monitor
  Super + Print            Captura de ventana
EOF
else
  cat <<'EOF'
  APLICACIONES
  Super + Enter             Terminal
  Super + Espacio           Lanzador
  Super + K                 Atajos
  Super + Esc               Energía
  Super + Shift + B         Navegador
  Super + Shift + Y         YouTFast
  Super + Shift + F         Archivos

  VENTANAS Y ESCRITORIOS
  Super + Q / W             Cerrar
  Super + F                 Pantalla completa
  Super + T                 Flotante
  Super + flechas           Enfocar
  Super + 1–9               Escritorios
  Super + Shift + 1–9       Mover a escritorio

  HERRAMIENTAS
  Super + L                 Bloquear
  Ctrl + Super + Espacio    Barra
  Ctrl + Super + S          btop
  Ctrl + Super + W          Wi-Fi
  Ctrl + Super + B          Bluetooth
  Ctrl + Super + P          PowerTOP
  Super + S                Captura de región
  Print                    Captura de región
  Shift + Print            Captura de monitor
  Super + Print            Captura de ventana
EOF
fi
while IFS= read -rsn1 key; do
  case "$key" in ''|q|Q|$'\e') break ;; esac
done
