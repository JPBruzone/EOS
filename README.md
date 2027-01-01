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
- `git`, Python 3, `sudo`, `pacman`, `makepkg`, `curl`, `gpg` y conexión a Internet.
- Ejecutar la instalación como **usuario normal**, no como root.
- Espacio libre suficiente: mínimo estimado 4 GiB para el sistema, 6 GiB adicionales para compilar Settings TUI desde fuente si falta o está desactualizado, 12 GiB para construir Brave Origin, 3 GiB para SpotiFast y 2 GiB por YouTFast/ZapFast, más 2 GiB para temporales si se compila desde AUR. Se suman si comparten partición. Para UKI, mínimo 256 MiB libres en la partición de arranque.

El instalador detecta las capacidades expuestas de la CPU y configura repositorios CachyOS y `Architecture` de Pacman antes de actualizar. Usa la clave oficial con huella completa verificada y no desactiva firmas. Conserva copias de `pacman.conf`. Si ya hay repositorios CachyOS de otro nivel, se detiene para evitar mezclar arquitecturas.

Se admite systemd-boot con UKI o entradas convencionales y GRUB. En sistemas UKI, conserva los parámetros de arranque y genera una imagen para `linux-cachyos` en la partición montada detectada; no elimina el kernel Arch. Con Secure Boot activo, la instalación se detiene antes de modificar repositorios porque requiere configurar la firma de la nueva UKI con tus propias claves.

## Instalación

```bash
git clone https://github.com/JPBruzone/EOS.git
cd EOS
```

Primero, consultá qué archivos se instalarían en tu carpeta personal. Esta vista previa **no instala paquetes ni reemplaza archivos**:

```bash
python3 -B tools/install-desktop.py
# Equivalente, incluso con selección de aplicaciones:
bash install.sh --preview --choose-apps
```

Después, iniciá la instalación:

```bash
bash install.sh
```

Para elegir aplicaciones adicionales durante el proceso:

```bash
bash install.sh --choose-apps
```

Las opciones son Brave Origin, SpotiFast, YouTFast, ZapFast y Neovim. Para cada paquete AUR que falte, EOS descarga el repositorio oficial, muestra el commit completo y el contenido de sus archivos, y solicita escribir `SI` para autorizar **ese commit** antes de verificar fuentes con `makepkg`, compilar como usuario normal e instalar. EOS comprueba de nuevo el commit y los archivos antes de compilar y antes de instalar; no acepta automáticamente PKGBUILD sin revisión. Enter u otra respuesta cancela sin instalar ese paquete. Al reejecutar `bash install.sh --choose-apps`, se omiten los paquetes AUR ya instalados; los pendientes vuelven a requerir autorización. Un clon interrumpido solo se reutiliza si está limpio y su commit coincide con el HEAD actual del AUR; de lo contrario se descarga otro sin borrar el anterior. También se aceptan paquetes previamente construidos y revisados mediante `--aur-package-dir`; `tools/build-aur.py` conserva el flujo manual. EOS fusiona `preferences-fragment.json` con las preferencias de Brave Origin, respaldando el archivo anterior; cerrá el navegador durante la instalación. `shields-review.json` contiene opciones para revisar en la interfaz del navegador, no un archivo de configuración importable.

El instalador configura el greeter original de EOS, Plymouth y zram (respeta un gestor de inicio o una configuración zram existentes). Instala `linux-cachyos-headers` solo si detecta módulos DKMS instalados. Compila Settings TUI desde las fuentes del repositorio, nunca desde un paquete binario preexistente. Incluye el bloqueo de Sway, la fuente original, un agente Polkit y servicios de audio del usuario; activa NetworkManager para el próximo arranque únicamente si no detecta otro gestor de red, y Bluetooth únicamente si hay adaptador. Si conserva otro gestor de red, la sección de red de Settings TUI requiere configurar NetworkManager aparte. Guarda copias de configuraciones del sistema antes de cambiarlas y de archivos personales reemplazados en `~/.local/state/eos/backups/`. Podés reejecutar `bash install.sh --choose-apps` después de un error; las descargas AUR fallidas quedan en `~/.cache/eos/aur/` para inspección y las completadas se limpian. Los builds fallidos de Settings TUI quedan en `~/.cache/eos/settings-build/`.

> **Antes de instalar:** el proceso modifica repositorios, ejecuta `pacman -Syu` e instala servicios y archivos de escritorio. Revisá el plan y los PKGBUILD antes de autorizar. Los registros están en `~/.local/state/eos/logs/`; no hay restauración automática. No ejecutes el instalador en un sistema que no quieras modificar.

Si falla una etapa, leé el registro más reciente en `~/.local/state/eos/logs/` y volvé a ejecutar el mismo comando. Para diagnosticar la configuración de Pacman, usá `pacman-conf Architecture`, `pacman-conf --repo-list` y `python3 hardware/detect-cpu.py --check-repos`; el instalador se detiene antes de actualizar si no coinciden. Si falla la clave, revisá la conexión a los servidores HKPS y compará la huella con la [documentación oficial de CachyOS](https://wiki.cachyos.org/cachyos_basic/download/); no desactives las firmas. Para problemas de UKI comprobá el montaje EFI con `bootctl --print-esp-path` y las entradas con `sudo bootctl list`. Los clones AUR fallidos quedan bajo `~/.cache/eos/aur/` para inspección; tras revisarlos podés borrar **solo** los subdirectorios generados por EOS que ya no necesites.

Pruebas aisladas para desarrolladores (no instalan nada): `python3 -m unittest discover -s tests -v`, `bash -n install.sh hardware/bootstrap-cachyos.sh`.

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
