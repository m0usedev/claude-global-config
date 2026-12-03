#!/usr/bin/env python3
import os
import subprocess
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Abre en el navegador el corrector de inglés y Google Translate, para escribir los prompts en inglés.

Uso:
  support_tools_copilot

Usa xdg-open en Linux y cmd.exe en WSL (lo detecta solo).
"""

import _style as style

LINKS = [
    "https://www.zerogpt.com/grammar-checker",
    "https://translate.google.com/?hl=es&sl=en&tl=es&op=translate",
]


def is_wsl() -> bool:
    """True si se ejecuta dentro de WSL (la versión de su kernel menciona Microsoft)."""
    try:
        with open("/proc/version") as version_file:
            return "microsoft" in version_file.read().lower()
    except OSError:
        return False


def build_open_command(url: str, wsl: bool) -> list[str]:
    """Comando que abre `url` en el navegador por defecto del sistema actual."""
    if wsl:
        # WSL no tiene navegador propio: se le pasa la URL a Windows, cuyo "start"
        # la abre como una pestaña nueva en la ventana del navegador que ya está abierta.
        return ["cmd.exe", "/c", "start", "", url]
    return ["xdg-open", url]


def open_url(url: str, wsl: bool) -> None:
    """Abre `url` en el navegador. Lanza FileNotFoundError si falta el programa que lo abre."""
    subprocess.run(
        build_open_command(url, wsl),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main() -> None:
    wsl = is_wsl()

    try:
        for url in LINKS:
            open_url(url, wsl)
    except FileNotFoundError as error:
        print(style.error(f"could not open the browser, '{error.filename}' not found"), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
