"""Entrada en el menú de aplicaciones (KDE, GNOME… cualquier escritorio Linux freedesktop).

    python teleprompter.py --install-menu     # crea "Apuntador" en el menú, con icono
    python teleprompter.py --uninstall-menu   # la quita

Crea ~/.local/share/applications/apuntador.desktop (que ejecuta run.sh de esta carpeta) y
copia el icono a ~/.local/share/icons/hicolor/scalable/apps/apuntador.svg.
Sin Qt: se usa antes de arrancar la interfaz.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from ..constants import DESKTOP_ID, ICON_PATH, PROJECT_DIR


def _data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))


def desktop_file_path() -> Path:
    return _data_home() / "applications" / f"{DESKTOP_ID}.desktop"


def icon_install_path() -> Path:
    return _data_home() / "icons" / "hicolor" / "scalable" / "apps" / f"{DESKTOP_ID}.svg"


def _quote(arg: str) -> str:
    """Comillas para la línea Exec de un .desktop (especificación freedesktop)."""
    escaped = "".join("\\" + c if c in '"`$\\' else c for c in arg)
    return f'"{escaped}"'


def desktop_entry(project_dir: Path = PROJECT_DIR) -> str:
    run_sh = project_dir / "run.sh"
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        "Name=Apuntador",
        "GenericName=Teleprompter",
        "Comment=Teleprompter transparente que sigue tu voz",
        f"Exec=bash {_quote(str(run_sh))}",
        f"Path={project_dir}",
        f"Icon={DESKTOP_ID}",
        "Terminal=false",
        "Categories=AudioVideo;Video;",
        "Keywords=guion;obs;grabar;voz;presentación;",
        "StartupNotify=true",
        "StartupWMClass=Teleprompter",
        "",
    ])


def _refresh_menu():
    """Que el menú de KDE vea el cambio enseguida (en otros escritorios no hace falta)."""
    for tool in ("kbuildsycoca6", "kbuildsycoca5"):
        if shutil.which(tool):
            subprocess.run([tool], capture_output=True, timeout=60)
            return


def install() -> int:
    if not sys.platform.startswith("linux"):
        print("La entrada de menú solo se puede instalar en Linux por ahora.")
        return 1
    icon = icon_install_path()
    icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ICON_PATH, icon)
    desktop = desktop_file_path()
    desktop.parent.mkdir(parents=True, exist_ok=True)
    desktop.write_text(desktop_entry(), encoding="utf-8")
    desktop.chmod(0o755)
    _refresh_menu()
    print(f"Listo: «Apuntador» está en el menú de aplicaciones.\n  {desktop}\n  {icon}")
    return 0


def uninstall() -> int:
    for path in (desktop_file_path(), icon_install_path()):
        if path.exists():
            path.unlink()
            print(f"Borrado {path}")
    _refresh_menu()
    return 0
