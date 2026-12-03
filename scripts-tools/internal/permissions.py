#!/usr/bin/env python3
"""
Aplica en Copilot CLI las reglas allow / ask / deny de ~/.copilot/permissions.json y settings.machine.json.

Copilot no lee reglas de permisos del settings.json del usuario. Este script las aplica de dos formas: como hook
PreToolUse, que deniega o hace preguntar según las reglas deny y ask, y como flags de arranque para las que Copilot
entiende (--allow-tool, --deny-tool, --add-dir). La lógica vive en tools/_permissions.py.

Uso:
  permissions.py guard              hook PreToolUse: deniega o pregunta si una regla deny o ask cubre la llamada
  permissions.py flags              imprime los flags de arranque, uno por línea
  permissions.py check <herramienta> <comando o ruta>
                                    dice qué decidiría el hook, para probar una regla (por ejemplo: check Bash "git push")

Se llama por su ruta: python3 ~/.copilot/scripts-tools/internal/permissions.py <subcomando>
Solo usa la librería estándar, así que el hook funciona aunque todavía no exista el venv.
"""

import os
import sys

# Los módulos compartidos (_permissions, _hooks...) viven en tools/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tools"))

import argparse

import _hooks
import _permissions


def run_guard() -> None:
    """
    Si leer las reglas falla, el hook deniega la llamada: sin reglas no se puede saber si es un push o un rm -rf.
    Copilot también deniega cuando un hook preToolUse falla, así que el resultado es el mismo, pero con un motivo claro.
    """
    event = _hooks.read_event()
    try:
        decision = _permissions.decide(_permissions.load_rules(), event.tool_name, event.tool_input, _hooks.event_cwd(event))
    except _permissions.PermissionsError as error:
        _hooks.emit_decision("deny", f"permissions guard could not read the rules: {error}")
        return
    if decision:
        _hooks.emit_decision(*decision)


def run_check(tool: str, value: str) -> None:
    key = "command" if _permissions.tool_kind(tool) == "shell" else "file_path"
    decision = _permissions.decide(_permissions.load_rules(), tool, {key: value}, os.getcwd())
    print(f"{decision[0]}: {decision[1]}" if decision else "no rule: Copilot decides (its own prompt or --allow-tool)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Reglas de permisos de Copilot CLI: hook PreToolUse y flags de arranque.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("guard", help="hook PreToolUse: deniega o pregunta según las reglas deny y ask")
    commands.add_parser("flags", help="imprime los flags de arranque de Copilot, uno por línea")
    check = commands.add_parser("check", help="dice qué decidiría el hook para una herramienta y un comando o ruta")
    check.add_argument("tool", help="Bash, Read o Edit (o el nombre de la herramienta en Copilot)")
    check.add_argument("value", help="el comando o la ruta")
    args = parser.parse_args()

    if args.command == "guard":
        run_guard()
        return
    try:
        if args.command == "flags":
            print("\n".join(_permissions.launch_args()))
        elif args.command == "check":
            run_check(args.tool, args.value)
    except _permissions.PermissionsError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
