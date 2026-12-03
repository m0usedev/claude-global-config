#!/usr/bin/env python3
"""
Arranca Copilot CLI con los plugins de los sistemas instalados, los directorios extra y los permisos traducibles.

Es lo que ejecuta el alias `copilot` de la shell, porque Copilot no carga por su cuenta settings.machine.json ni las
reglas de permissions.json, y necesita un --plugin-dir por cada sistema. Los argumentos que recibe pasan
detrás de los suyos. Con un subcomando (`copilot login`, `copilot plugin list`…) o con --help/--version, ejecuta
Copilot tal cual, solo con los plugins en los subcomandos que los listan.

Uso:
  launch.py [argumentos de copilot]     lo mismo que `copilot`, con los flags de la configuración delante
  launch.py --print-args                imprime la línea que ejecutaría, sin arrancar Copilot

Alias (lo comprueba check_copilot_config):
  alias copilot='python3 "$HOME/.copilot/scripts-tools/internal/launch.py"'

Solo usa la librería estándar.
"""

import os
import sys

# Los módulos compartidos (_permissions...) viven en tools/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tools"))

import shlex
import shutil

import _permissions

SUBCOMMANDS = {"app", "login", "help", "init", "config", "update", "version", "workflow", "sessions", "memories",
               "plugin", "mcp", "skill", "instruction", "lsp", "sandbox", "completion"}
# Subcomandos que listan lo que traen los plugins: con ellos sí se pasan los --plugin-dir
PLUGIN_SUBCOMMANDS = {"plugin", "skill", "instruction"}
PASSTHROUGH_FLAGS = {"-h", "--help", "-v", "--version"}


def real_copilot() -> str:
    """El ejecutable de Copilot del PATH. El alias no cuenta: no está en el PATH."""
    found = shutil.which("copilot")
    if not found:
        print("Error: copilot is not installed or not on the PATH", file=sys.stderr)
        sys.exit(1)
    return found


def build_command(user_args: list[str]) -> list[str]:
    command = [real_copilot()]
    first = user_args[0] if user_args else ""
    if first in SUBCOMMANDS or first in PASSTHROUGH_FLAGS:
        extra = _permissions.plugin_args() if first in PLUGIN_SUBCOMMANDS else []
        return [*command, *extra, *user_args]
    try:
        extra = _permissions.launch_args()
    except _permissions.PermissionsError as error:
        print(f"Warning: permissions not loaded ({error}); starting with the plugins only", file=sys.stderr)
        extra = _permissions.plugin_args()
    return [*command, *extra, *user_args]


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["--print-args"]:
        print(shlex.join(build_command(args[1:])))
        return
    command = build_command(args)
    os.execv(command[0], command)


if __name__ == "__main__":
    main()
