#!/usr/bin/env bash
set -euo pipefail

if ! command -v start-hyprland >/dev/null 2>&1; then
  echo 'No encuentro start-hyprland. Comprobá la instalación de Hyprland.' >&2
  exit 1
fi

mkdir -p "$HOME/.config/hypr"
config_dir="$HOME/.config/hypr"
for f in hyprland.conf hyprland.lua; do
  if [[ -f "$config_dir/$f" ]]; then
    mv "$config_dir/$f" "$config_dir/$f.efficientos-backup-$(date +%Y%m%d%H%M%S)"
  fi
done

cat > "$config_dir/hyprland.lua" <<'LUA'
-- EfficientOS | Hyprland 0.57
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })

hl.config({
    input = { kb_layout = "latam", follow_mouse = 1 },
    general = {
        gaps_in = 0,
        gaps_out = 0,
        border_size = 1,
        layout = "dwindle",
    },
    decoration = {
        rounding = 0,
        blur = { enabled = false },
        shadow = { enabled = false },
    },
    animations = { enabled = false },
    misc = {
        disable_hyprland_logo = true,
        force_default_wallpaper = -1,
    },
})

hl.bind("SUPER + Return", hl.dsp.exec_cmd("foot"))
hl.bind("SUPER + D", hl.dsp.exec_cmd("fuzzel"))
hl.bind("SUPER + Q", hl.dsp.window.close())
hl.bind("SUPER + SHIFT + E", hl.dsp.exit())
for i = 1, 3 do
    hl.bind("SUPER + " .. i, hl.dsp.focus({ workspace = i }))
    hl.bind("SUPER + SHIFT + " .. i, hl.dsp.window.move({ workspace = i }))
end
LUA

echo 'Configuración Lua instalada; la configuración anterior se guardó como copia de seguridad.'
echo 'Ahora ejecutá: start-hyprland'
