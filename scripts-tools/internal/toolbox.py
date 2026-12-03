#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Contexto mínimo de lo que trae la configuración, para que Copilot lo tenga presente en cada sesión y lo recomiende.

Lista los comandos de scripts-tools con su resumen, las skills propias y los sistemas (instalados y disponibles).
Todo sale de los propios archivos (docstrings, SKILL.md, system.json y el registro del equipo), así que no hay
ninguna lista que mantener a mano: al añadir un comando, una skill o un sistema, aparece solo.

Uso:
  toolbox.py context    hook UserPromptSubmit: imprime el resumen para Copilot (solo en el primer mensaje
                        de cada sesión)

Se llama por su ruta: python3 ~/.copilot/scripts-tools/internal/toolbox.py context
Solo usa la librería estándar, así que el hook funciona aunque todavía no exista el venv.
"""

# Los módulos compartidos (_catalog, _systems...) viven en tools/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tools"))

import argparse

import _hooks
import _systems
from _catalog import collect_skills, collect_tools


def systems_lines() -> list[str]:
    """Una línea para los instalados (con cuántas instancias) y otra para los que se podrían instalar."""
    try:
        available = _systems.available_systems()
        registry = _systems.Registry()
    except _systems.SystemsError:
        return ["- Systems: could not be read (run `python3 ~/.copilot/scripts-tools/internal/systems.py list`)."]
    installed = [system_id for system_id in registry.installed_ids() if system_id in available]
    lines = []
    if installed:
        described = [f"{system_id} ({len(registry.instances(system_id))} instance(s))" for system_id in installed]
        lines.append("- Installed systems: " + ", ".join(described) + ". Their own context and skills say how to use them.")
    else:
        lines.append("- Installed systems: none.")
    missing = [manifest for system_id, manifest in available.items() if system_id not in installed]
    if missing:
        lines.append("- Systems available but not installed (suggest installing one when it would help; "
                     "install-update-systems skill): " + "; ".join(f"{m.id}: {m.description}" for m in missing) + ".")
    return lines


def print_context() -> None:
    """Hook UserPromptSubmit: el resumen se añade al contexto de Copilot en el primer mensaje de la sesión."""
    if not _hooks.first_time_in_session(_hooks.read_event(), "toolbox"):
        return
    lines = ["Toolbox of the user's Copilot configuration (copilot-code branch of claude-global-config, ~/.copilot):"]
    tools = collect_tools()
    if tools:
        lines.append("- Commands the user runs in a terminal (scripts-tools):")
        lines += [f"  - {tool.name}: {tool.summary or '(no docstring)'}" for tool in tools]
    skills = collect_skills()
    if skills:
        lines.append("- Custom skills (descriptions in the skill list): " + ", ".join(skill.name for skill in skills) + ".")
    lines += systems_lines()
    lines.append("Follow the 'Toolbox' rule of the global instructions: when one of these fits what the user is doing, "
                 "recommend it or remind them in one line. Details: copilot-config-guide skill or `copilot_tools <command>`.")
    _hooks.emit_context("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description="Contexto de comandos, skills y sistemas para Copilot (solo para Copilot).")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("context", help="hook UserPromptSubmit: imprime el resumen de comandos, skills y sistemas")
    args = parser.parse_args()
    if args.command == "context":
        try:
            print_context()
        except Exception as error:  # un hook roto no debe impedir que empiece la sesión
            print(f"Toolbox context unavailable: {error}", file=sys.stderr)


if __name__ == "__main__":
    main()
