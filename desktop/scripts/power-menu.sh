#!/usr/bin/env bash
# Compact floating terminal menu; no action runs without selection.
set -euo pipefail

names=('Apagar' 'Reiniciar' 'Suspender' 'Hibernar' 'Bloquear')
symbols=('' '' '󰒲' '' '')
selection=0
count=${#names[@]}

# Foot may report its temporary startup size before the compositor applies
# --window-size-chars, so use five options plus one row above and below.
row_width=14
rows=7
cols=20

menu_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
printf '\033[?25l'
trap 'printf "\033[?25h"' EXIT
if [[ -S ${SWAYSOCK:-/dev/null} || -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]]; then
  python3 "$menu_dir/close-on-blur.py" eos-power-menu "$BASHPID" &
  watcher=$!
  trap 'kill "$watcher" 2>/dev/null || :; printf "\033[?25h"' EXIT
fi

center_text() {
  local row=$1 text=$2 column
  column=$(( (cols - ${#text}) / 2 + 1 ))
  (( column > 0 )) || column=1
  printf '\033[%d;%dH%s' "$row" "$column" "$text"
}

draw() {
  local first_row column i
  first_row=$(( (rows - count) / 2 + 1 ))
  column=$(( (cols - row_width) / 2 + 1 ))
  (( first_row > 0 )) || first_row=1
  (( column > 0 )) || column=1
  printf '\033[2J\033[H'
  for i in "${!names[@]}"; do
    printf '\033[%d;%dH' "$(( first_row + i ))" "$column"
    if (( i == selection )); then
      printf '\033[7m %s  %-9s \033[0m' "${symbols[i]}" "${names[i]}"
    else
      printf ' %s  %-9s ' "${symbols[i]}" "${names[i]}"
    fi
  done
}

message() {
  printf '\033[2J\033[H'
  center_text "$(( (rows + 1) / 2 ))" "$1"
  IFS= read -rsn1 _ || true
}

# Wait for Foot/Sway to apply the requested size; drawing beforehand lets
# the compositor's resize scroll the first option out of view.
if [[ -t 0 ]]; then
  sleep 0.15
fi

while :; do
  draw
  IFS= read -rsn1 key || exit 0
  case "$key" in
    q|Q) exit 0 ;;
    $'\e')
      # Esc alone cancels; arrow keys begin with Esc [ A/B.
      if ! IFS= read -rsn1 -t 0.1 next; then exit 0; fi
      if [[ $next == '[' ]]; then
        IFS= read -rsn1 -t 0.1 next || continue
        case "$next" in
          A) selection=$(( (selection + count - 1) % count )) ;;
          B) selection=$(( (selection + 1) % count )) ;;
        esac
      fi ;;
    k|K) selection=$(( (selection + count - 1) % count )) ;;
    j|J) selection=$(( (selection + 1) % count )) ;;
    '')
      if (( selection == 4 )); then
        if [[ -n ${SWAYSOCK:-} ]] && command -v swaylock >/dev/null; then
          exec swaylock -f -c 000000
        elif command -v hyprlock >/dev/null; then
          exec hyprlock
        else
          if [[ -n ${SWAYSOCK:-} ]]; then
            message 'Instalá swaylock.'
          else
            message 'Instalá hyprlock.'
          fi
        fi
        continue
      fi
      case $selection in
        0) command=(systemctl poweroff) ;;
        1) command=(systemctl reboot) ;;
        2) command=(systemctl suspend) ;;
        3) command=(systemctl hibernate) ;;
      esac
      if ! "${command[@]}"; then
        message 'No disponible.'
      else
        exit 0
      fi ;;
  esac
done
