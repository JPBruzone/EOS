#!/usr/bin/env bash
# Sway equivalent of the Hyprland Print / Shift+Print / Super+Print shortcuts.
set -euo pipefail

mode="${1:-region}"
case "$mode" in
  region) selector=(slurp) ;;
  output) selector=(slurp -o) ;;
  window) selector=(slurp -r) ;;
  *) echo "Uso: $0 region|output|window" >&2; exit 2 ;;
esac

# Closing the selection with Escape does not create an empty image.
if [[ $mode == window ]]; then
  if ! geometry="$(swaymsg -t get_tree -r | jq -r \
    '.. | objects | select(.app_id and .rect) | .rect | "\(.x),\(.y) \(.width)x\(.height)"' \
    | "${selector[@]}")" || [[ -z $geometry ]]; then
    exit 0
  fi
elif ! geometry="$("${selector[@]}")" || [[ -z $geometry ]]; then
  exit 0
fi

directory="${XDG_PICTURES_DIR:-$HOME/Pictures}/Screenshots"
mkdir -p "$directory"
image="$directory/EOS-$(date +%Y%m%d-%H%M%S-%N).png"
temporary="$(mktemp "$directory/.eos-shot-XXXXXXXX.png")"
trap 'rm -f -- "$temporary"' EXIT
grim -g "$geometry" "$temporary"
mv -- "$temporary" "$image"
wl-copy --type image/png < "$image"
