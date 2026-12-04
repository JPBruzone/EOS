# Minimal Arch — prototipo inicial

Arch Linux + Hyprland, sin animaciones ni barra de estado, fondo negro y control por teclado.

## Requisitos

Arch Linux ya instalado, Internet, `git`, `sudo`, NetworkManager configurado y sesión de usuario normal. El script **no** instala Arch, el kernel CachyOS ni modifica discos o gestor de arranque.

## Instalación en Arch

```bash
git clone https://github.com/TU_USUARIO/minimal-arch.git
cd minimal-arch
bash install.sh
start-hyprland
```

Sustituir TU_USUARIO por el nombre de usuario de GitHub y publicar previamente los archivos de este ZIP en el repositorio.

## Atajos

- Super+Enter: terminal
- Super+D: lanzador
- Super+Q: cerrar ventana
- Super+F: pantalla completa
- Super+1/2/3: cambiar de espacio
- Super+Shift+1/2/3: mover ventana
- Super+Shift+E: salir de Hyprland

## Diseño

Base mínima deliberada: sin Waybar, sin Mako y sin navegador. Son módulos futuros opcionales. No borra configuraciones previas: crea una copia antes de sustituir `hyprland.conf`.

No ejecutar scripts descargados sin revisarlos; inspectar `install.sh` antes de su uso. Hyprland evoluciona rápidamente y la configuración puede requerir ajustes conforme a la versión instalada.
