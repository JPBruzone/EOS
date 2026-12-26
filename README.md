# EOS

<p align="center">
  <img src="assets/wallpapers/eos_ascii_small.png" alt="Logo de EOS" width="180">
</p>

<p align="center"><strong>Efficient · Elegant · Economical · Essential · Effortless</strong></p>

EOS es un escritorio minimalista basado en **Sway** para instalaciones existentes de **Arch Linux o CachyOS**. Reúne configuración, aplicaciones y atajos en un entorno listo para usar. No es una distribución independiente ni una imagen ISO.

## La idea detrás de EOS

- **Efficient:** flujo de trabajo centrado en el teclado y el gestor de ventanas Sway.
- **Elegant:** interfaz coherente, con fondo, cursores y configuración visual propios.
- **Economical:** selección de herramientas enfocada en lo necesario, sin promesas de rendimiento para todo hardware.
- **Essential:** terminal, lanzador, gestor de archivos, monitor del sistema y controles habituales al alcance.
- **Effortless:** instalador guiado, selección de aplicaciones opcionales y vista previa antes de aplicar cambios.

## Qué incluye

- Escritorio Wayland con **Sway**, terminal **foot** y lanzador **fuzzel**.
- Configuración para **Yazi**, **btop** y **VLC**; Neovim se puede seleccionar como opcional.
- Menús de atajos y energía, capturas de pantalla, controles de volumen y brillo.
- Fondo y cursores EOS, además de una herramienta de ajustes en terminal (`eos-settings-tui`).

## Requisitos

- Arch Linux o CachyOS ya instalado en un equipo x86-64.
- `git`, Python 3, `sudo`, `pacman` y conexión a Internet.
- Ejecutar la instalación como **usuario normal**, no como root.

El instalador usa `pacman` para actualizar el sistema e instalar paquetes. En una instalación de Arch compatible puede ofrecer configurar repositorios de CachyOS según la CPU; revisá y confirmá los cambios antes de continuar.

## Instalación

```bash
git clone https://github.com/JPBruzone/EOS.git
cd EOS
```

Primero, consultá qué archivos se instalarían en tu carpeta personal. Esta vista previa **no instala paquetes ni reemplaza archivos**:

```bash
python3 tools/install-desktop.py
```

Después, iniciá la instalación:

```bash
bash install.sh
```

Para elegir aplicaciones adicionales durante el proceso:

```bash
bash install.sh --choose-apps
```

Las opciones son Brave, SpotiFast, YouTFast, ZapFast y Neovim. Las aplicaciones opcionales provenientes de AUR **no se descargan ni compilan automáticamente**: deben estar instaladas o contar con paquetes construidos localmente y revisados, indicados mediante `--aur-package-dir`. Para preparar esos paquetes, consultá `tools/build-aur.py`.

> **Antes de instalar:** el proceso puede modificar la configuración de repositorios y ejecuta una actualización completa con `pacman -Syu`. También instala archivos en tu carpeta personal. Si encuentra archivos existentes, guarda copias en `~/.local/state/eos/backups/`; no hay restauración automática.

## Atajos principales

`Super` es la tecla Windows/Meta. La lista completa está disponible con **Super + K** dentro de EOS.

| Atajo | Acción |
| --- | --- |
| `Super + Enter` | Abrir terminal |
| `Super + Espacio` | Abrir lanzador |
| `Super + K` | Ver atajos |
| `Super + Escape` | Abrir menú de energía |
| `Super + Shift + B` | Abrir navegador |
| `Super + Shift + F` | Abrir Yazi |
| `Super + 1…0` | Cambiar de escritorio |
| `Print` | Capturar una región |

Los accesos a aplicaciones opcionales requieren que esas aplicaciones estén instaladas.

## Organización del repositorio

| Ruta | Contenido |
| --- | --- |
| `desktop/` | Configuración de Sway, foot y fuzzel; scripts del escritorio |
| `apps/` | Configuración de aplicaciones |
| `assets/` | Fondo y cursores |
| `profiles/` | Lista de paquetes predeterminados |
| `hardware/` | Detección de CPU y preparación de repositorios |
| `packaging/` | Paquete local para la herramienta de ajustes |
| `tools/` | Instalador, perfiles y preparación de paquetes AUR |

**EOS: Efficient · Elegant · Economical · Essential · Effortless.**
