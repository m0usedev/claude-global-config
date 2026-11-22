#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Arranca Claude Code con un perfil predefinido de modelo, effort y thinking. Todos los perfiles empiezan en modo plan.

Uso:
  claude_setup <super-easy|easy|normal|hard>

Perfiles:
  super-easy   Sonnet, effort medium, thinking apagado    tareas triviales
  easy         Sonnet, effort high, thinking apagado      tareas sencillas que requieren algo de cuidado
  normal       Opus, effort medium, thinking activado     el día a día
  hard         Opus, effort high, thinking activado       tareas complejas

Si existe ~/.claude/settings.machine.json, se pasa con --settings.
Si existe ~/.claude/systems-enabled/ (los plugins de los sistemas instalados), se pasa con --plugin-dir.
"""

import _style as style

MODES = {
    "super-easy": {
        "env": {"MAX_THINKING_TOKENS": "0"},
        "args": ["claude", "--permission-mode", "plan", "--model", "sonnet", "--effort", "medium"],
    },
    "easy": {
        "env": {"MAX_THINKING_TOKENS": "0"},
        "args": ["claude", "--permission-mode", "plan", "--model", "sonnet", "--effort", "high"],
    },
    "normal": {
        "env": {},
        "args": ["claude", "--permission-mode", "plan", "--model", "opus", "--effort", "medium"],
    },
    "hard": {
        "env": {},
        "args": ["claude", "--permission-mode", "plan", "--model", "opus", "--effort", "high"],
    },
}


# Ajustes solo de este equipo (no versionados). Claude Code no los carga por su cuenta.
MACHINE_SETTINGS = os.path.expanduser("~/.claude/settings.machine.json")
# Un symlink por sistema instalado; Claude Code carga como plugin cada subcarpeta
SYSTEMS_ENABLED = os.path.expanduser("~/.claude/systems-enabled")


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in MODES:
        print(style.error(f"Usage: {os.path.basename(sys.argv[0])} <{'|'.join(MODES)}>"), file=sys.stderr)
        print(style.hint("see the profiles with: claude_tools claude_setup"), file=sys.stderr)
        sys.exit(1)

    mode = MODES[sys.argv[1]]
    env = {**os.environ, **mode["env"]}
    args = list(mode["args"])
    if os.path.exists(MACHINE_SETTINGS):
        args += ["--settings", MACHINE_SETTINGS]
    if os.path.isdir(SYSTEMS_ENABLED):
        args += ["--plugin-dir", SYSTEMS_ENABLED]
    os.execvpe(args[0], args, env)


if __name__ == '__main__':
    main()
