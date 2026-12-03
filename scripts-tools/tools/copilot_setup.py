#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Arranca Copilot CLI con un perfil predefinido de modelo y effort. Todos los perfiles empiezan en modo plan.

Uso:
  copilot_setup <super-easy|easy|normal|hard>

Perfiles:
  super-easy   Sonnet 5.5, effort medium    tareas triviales
  easy         Sonnet 5.5, effort high      tareas sencillas que requieren algo de cuidado
  normal       Opus 5.5, effort medium      el día a día
  hard         Opus 5.5, effort high        tareas complejas

Copilot no tiene un interruptor de thinking aparte: el razonamiento lo marca el effort.
Como el alias `copilot`, pasa los plugins de los sistemas instalados (~/.copilot/systems-enabled), los
directorios extra y las reglas de permissions.json y settings.machine.json que Copilot entiende como flags.
"""

import _permissions
import _style as style

MODES = {
    "super-easy": ["--mode", "plan", "--model", "claude-sonnet-5.5", "--reasoning-effort", "medium"],
    "easy": ["--mode", "plan", "--model", "claude-sonnet-5.5", "--reasoning-effort", "high"],
    "normal": ["--mode", "plan", "--model", "claude-opus-5.5", "--reasoning-effort", "medium"],
    "hard": ["--mode", "plan", "--model", "claude-opus-5.5", "--reasoning-effort", "high"],
}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in MODES:
        print(style.error(f"Usage: {os.path.basename(sys.argv[0])} <{'|'.join(MODES)}>"), file=sys.stderr)
        print(style.hint("see the profiles with: copilot_tools copilot_setup"), file=sys.stderr)
        sys.exit(1)

    try:
        config_args = _permissions.launch_args()
    except _permissions.PermissionsError as error:
        print(style.error(f"permissions not loaded ({error}); starting with the plugins only"), file=sys.stderr)
        config_args = _permissions.plugin_args()
    args = ["copilot", *config_args, *MODES[sys.argv[1]]]
    os.execvp(args[0], args)


if __name__ == '__main__':
    main()
