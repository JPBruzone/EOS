#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -eq 0 ]]; then
  echo 'Ejecutá este archivo con tu usuario habitual, sin sudo.' >&2
  exit 1
fi

config_dir="$HOME/.config/hypr"
mkdir -p "$config_dir"
backup="$config_dir/backup-efficientos-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$backup"
for f in hyprland.lua hyprland.conf; do
  if [[ -f "$config_dir/$f" ]]; then
    cp -p "$config_dir/$f" "$backup/$f"
  fi
done

cat > "$config_dir/hyprland.lua" <<'LUA'
-- EfficientOS: atajos cotidianos inspirados en Omarchy, Hyprland 0.57.x
-- Sin herramientas exclusivas de Omarchy ni servicios adicionales.
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })
hl.config({
    input = { kb_layout = "latam", follow_mouse = 1 },
    general = {
        gaps_in = 0, gaps_out = 0, border_size = 1, layout = "dwindle",
        col = { active_border = "rgba(888888ff)", inactive_border = "rgba(202020ff)" },
    },
    decoration = {
        rounding = 0,
        blur = { enabled = false },
        shadow = { enabled = false },
    },
    animations = { enabled = false },
    misc = { disable_hyprland_logo = true, force_default_wallpaper = -1, vfr = true },
})

-- Aplicaciones: no se instalan automáticamente navegador o gestor de archivos.
local browser = [[sh -c 'for app in brave firefox chromium google-chrome; do if command -v "$app" >/dev/null 2>&1; then exec "$app"; fi; done; echo "Instalá un navegador" >&2']]
local files = [[sh -c 'for app in thunar nautilus pcmanfm dolphin; do if command -v "$app" >/dev/null 2>&1; then exec "$app"; fi; done; echo "Instalá un explorador de archivos" >&2']]
hl.bind("SUPER + Return", hl.dsp.exec_cmd("foot"))
hl.bind("SUPER + Space", hl.dsp.exec_cmd("fuzzel"))
hl.bind("SUPER + D", hl.dsp.exec_cmd("fuzzel"))
hl.bind("SUPER + SHIFT + B", hl.dsp.exec_cmd(browser))
hl.bind("SUPER + SHIFT + F", hl.dsp.exec_cmd(files))

-- Ventanas
hl.bind("SUPER + W", hl.dsp.window.close())
hl.bind("SUPER + Q", hl.dsp.window.close())
hl.bind("SUPER + F", hl.dsp.window.fullscreen({ mode = "fullscreen" }))
hl.bind("SUPER + ALT + F", hl.dsp.window.fullscreen({ mode = "maximized" }))
hl.bind("SUPER + T", hl.dsp.window.float({ action = "toggle" }))
hl.bind("SUPER + J", hl.dsp.layout("togglesplit"))
hl.bind("SUPER + SHIFT + E", hl.dsp.exit())

local directions = { LEFT = "l", RIGHT = "r", UP = "u", DOWN = "d" }
for key, dir in pairs(directions) do
    hl.bind("SUPER + " .. key, hl.dsp.focus({ direction = dir }))
    hl.bind("SUPER + SHIFT + " .. key, hl.dsp.window.swap({ direction = dir }))
end
hl.bind("SUPER + mouse:272", hl.dsp.window.drag(), { mouse = true })
hl.bind("SUPER + mouse:273", hl.dsp.window.resize(), { mouse = true })

-- Espacios de trabajo y scratchpad
for n = 1, 9 do
    hl.bind("SUPER + " .. n, hl.dsp.focus({ workspace = n }))
    hl.bind("SUPER + SHIFT + " .. n, hl.dsp.window.move({ workspace = n }))
end
hl.bind("SUPER + TAB", hl.dsp.focus({ workspace = "m+1" }))
hl.bind("SUPER + SHIFT + TAB", hl.dsp.focus({ workspace = "m-1" }))
hl.bind("SUPER + S", hl.dsp.workspace.toggle_special("scratchpad"))
hl.bind("SUPER + ALT + S", hl.dsp.window.move({ workspace = "special:scratchpad", follow = false }))

-- Cambiar disposición del escritorio: dwindle -> scrolling -> master -> monocle
hl.bind("SUPER + L", function()
    local layouts = { "dwindle", "scrolling", "master", "monocle" }
    local ws = hl.get_active_special_workspace() or hl.get_active_workspace()
    if not ws then return end
    local next_layout = layouts[1]
    for i, layout in ipairs(layouts) do
        if ws.tiled_layout == layout then
            next_layout = layouts[i % #layouts + 1]
            break
        end
    end
    hl.workspace_rule({ workspace = ws.addressable_name, layout = next_layout })
end)

-- Teclas multimedia. Requieren los comandos respectivos ya instalados.
hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"), { locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"), { locked = true, repeating = true })
hl.bind("XF86AudioMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"), { locked = true })
hl.bind("XF86MonBrightnessUp", hl.dsp.exec_cmd("brightnessctl set 5%+"), { locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("brightnessctl set 5%-"), { locked = true, repeating = true })
LUA

# Un archivo antiguo puede competir con la configuración Lua moderna.
if [[ -f "$config_dir/hyprland.conf" ]]; then
  mv "$config_dir/hyprland.conf" "$backup/hyprland.conf.disabled"
fi

echo "EfficientOS: configuración instalada. Respaldo: $backup"
echo 'Reiniciá la sesión de Hyprland para activar los nuevos atajos.'
echo 'Si algo falla, restaurá la configuración anterior desde esa carpeta de respaldo.'
