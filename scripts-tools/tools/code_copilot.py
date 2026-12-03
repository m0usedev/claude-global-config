#!/usr/bin/env python3
import os
import sys
from pathlib import Path

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Abre ~/.copilot en VS Code.

Uso:
  code_copilot

Necesita la CLI `code` (en VS Code: Command Palette > Shell Command: Install 'code' command in PATH).
"""

import _style as style


def main():
    copilot_dir = Path.home() / ".copilot"

    try:
        os.execvp("code", ["code", str(copilot_dir)])
    except FileNotFoundError:
        print(style.error("'code' command not found"), file=sys.stderr)
        print(
            style.hint("install the VS Code CLI: Command Palette > Shell Command: Install 'code' command in PATH"),
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == '__main__':
    main()
