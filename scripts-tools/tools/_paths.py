"""
Rutas escritas por el usuario o guardadas en los archivos de configuración: cómo se resuelven y cómo se guardan.

No es un comando: lo usan _workspace, _systems y los scripts que guardan rutas. Solo usa la librería estándar.
"""

import os
from pathlib import Path


def resolve(path: str | Path) -> Path:
    """Versión absoluta y sin symlinks de una ruta escrita por el usuario o guardada en un archivo."""
    return Path(os.path.realpath(os.path.expanduser(str(path))))


def to_stored_path(path: str | Path) -> str:
    """Las rutas dentro del home se guardan como `~/x` para que el archivo sirva igual para cualquier usuario."""
    absolute = resolve(path)
    home = Path.home()
    if absolute == home:
        return "~"
    if absolute.is_relative_to(home):
        return f"~/{absolute.relative_to(home)}"
    return str(absolute)


def is_within(path: Path, parent: Path) -> bool:
    return path == parent or path.is_relative_to(parent)
