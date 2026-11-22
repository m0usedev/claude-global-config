#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Lista los comandos de scripts-tools: cuáles están instalados, qué hacen y cómo se usan.

La información sale de la docstring de cada script (el primer texto del archivo), así que está al día
mientras lo estén las docstrings. Los scripts se leen, no se ejecutan: ejecutar uno para ver su ayuda
podría abrir el navegador o arrancar Claude. La única excepción es `--help` en los scripts hechos con
argparse, que es seguro y da sus parámetros exactos.

Uso:
  claude_tools                  en una terminal, lista para elegir un comando con las flechas (o escribiendo
                                para filtrar) y ver su ayuda completa; fuera de una terminal, la tabla
  claude_tools --list           tabla con todos los comandos, si están instalados y qué hacen, sin la lista
  claude_tools <comando>        ayuda completa de un comando (docstring + su --help si usa argparse)
  claude_tools --json           la misma tabla en JSON
  claude_tools --check          termina con 1 si algún comando no tiene docstring (lo usa check_claude_config)
"""

import argparse
import ast
import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import _style as style

TOOLS_DIR = Path(__file__).resolve().parent
BIN_DIR = Path.home() / ".local" / "bin"


@dataclass
class Tool:
    """Un comando de scripts-tools, descrito a partir de su archivo."""
    name: str
    path: str
    installed: str      # linked | not linked | conflict
    summary: str
    docstring: str
    uses_argparse: bool


def read_docstring(source: str) -> str:
    """Primer texto literal a nivel de módulo. Los scripts lo ponen después de la cabecera del venv, así que no es una docstring formal."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return node.value.value.strip()
    return ""


def link_status(script: Path) -> str:
    """Si ~/.local/bin tiene el comando apuntando a este script."""
    link = BIN_DIR / script.stem
    if link.is_symlink() and link.resolve() == script.resolve():
        return "linked"
    if link.exists() or link.is_symlink():
        return "conflict"
    return "not linked"


def describe(script: Path) -> Tool:
    source = script.read_text()
    docstring = read_docstring(source)
    # El resumen es la primera frase del primer párrafo
    paragraph = " ".join(docstring.split("\n\n", 1)[0].split())
    summary = re.split(r"(?<=[.!?])\s", paragraph, maxsplit=1)[0]
    return Tool(script.stem, str(script), link_status(script), summary, docstring, "argparse.ArgumentParser(" in source)


def collect_tools() -> list[Tool]:
    return [describe(script) for script in sorted(TOOLS_DIR.glob("[!_]*.py"))]


def argparse_help(tool: Tool) -> str:
    """`--help` de un script con argparse. argparse lo imprime y termina antes de que el script haga nada."""
    result = subprocess.run([sys.executable, tool.path, "--help"], capture_output=True, text=True, timeout=15)
    return result.stdout.strip()


INSTALL_STATUS = {"linked": "ok", "not linked": "missing", "conflict": "warning"}
# Una línea de la docstring como `  manage_workspace list     solo muestra la configuración`: el comando, un hueco y su descripción
USAGE_LINE = re.compile(r"^(\s+)(\S.*?)(\s{2,})(\S.*)$")


def print_table(tools: list[Tool]) -> None:
    print(style.title("scripts-tools commands"))
    print()
    rows = [
        [style.symbol(INSTALL_STATUS[tool.installed]), style.paint(tool.name, "bold"), tool.summary or "(no docstring)"]
        for tool in tools
    ]
    print(style.table(rows, gap=2))
    legend = f"{style.symbol('ok')} installed   {style.symbol('missing')} not linked   {style.symbol('warning')} another file uses the name"
    print(f"\n  {legend}")
    print(style.hint("details of one command: claude_tools <command>"))
    if any(tool.installed == "not linked" for tool in tools):
        print(style.hint("link the missing ones: python3 ~/.claude/scripts-tools/install.py"))
    print()


def format_docstring(docstring: str) -> str:
    """Docstring con los títulos de sección (`Uso:`) resaltados y cada línea de uso separada en comando y descripción."""
    lines = []
    for line in docstring.splitlines():
        usage = USAGE_LINE.match(line)
        if line and not line[0].isspace() and line.rstrip().endswith(":"):
            lines.append(style.section(line).lstrip("\n"))
        elif usage:
            indent, command, gap, description = usage.groups()
            lines.append(f"{indent}{style.paint(command, 'cyan')}{gap}{style.muted(description)}")
        elif line.startswith("  "):
            lines.append(style.paint(line, "cyan"))
        else:
            lines.append(line)
    return "\n".join(lines)


def print_detail(tool: Tool) -> None:
    print(style.title(tool.name))
    print(style.label("status", f"{style.symbol(INSTALL_STATUS[tool.installed])} {tool.installed}"))
    print(style.label("file", tool.path))
    print()
    print(format_docstring(tool.docstring) if tool.docstring else style.muted("(this script has no docstring)"))
    if tool.uses_argparse:
        print(style.section("--help"))
        print(style.muted(argparse_help(tool)))
    print()


def choice_title(tool: Tool, name_width: int) -> str:
    """Línea de un comando en la lista: estado, nombre y resumen, recortada para que quepa en una sola línea."""
    status = style.STATUS[INSTALL_STATUS[tool.installed]][0]
    line = f"{status} {tool.name.ljust(name_width)}  {tool.summary or '(no docstring)'}"
    room = shutil.get_terminal_size((120, 20)).columns - 4  # lo que ocupa el puntero de questionary
    return line if style.visible_width(line) <= room else line[: room - 1] + "…"


def run_picker(tools: list[Tool]) -> None:
    """Lista para elegir un comando y ver su ayuda. Vuelve a la lista después de cada uno hasta elegir Exit o pulsar Ctrl+C."""
    import questionary

    name_width = max(len(tool.name) for tool in tools)
    choices = [questionary.Choice(choice_title(tool, name_width), value=tool) for tool in tools]
    exit_choice = questionary.Choice("Exit")  # sin value, questionary devuelve el título: "Exit"
    last = None
    while True:
        tool = questionary.select(
            "Command to see in detail:",
            choices=[*choices, exit_choice],
            default=next((choice for choice in choices if choice.value is last), None),
            instruction="(arrows to move, type to filter, Enter to open)",
            use_search_filter=True,
            use_jk_keys=False,
        ).ask()  # .ask() devuelve None con Ctrl+C
        if not isinstance(tool, Tool):
            return
        print_detail(tool)
        last = tool


def interactive_terminal() -> bool:
    """El selector solo tiene sentido si una persona escribe y lee en una terminal (Claude, tuberías y hooks no)."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def main() -> None:
    parser = argparse.ArgumentParser(description="Lista los comandos de scripts-tools y cómo se usan.")
    parser.add_argument("command", nargs="?", help="muestra la ayuda completa de este comando")
    parser.add_argument("--list", action="store_true", help="muestra la tabla aunque estés en una terminal, sin la lista para elegir")
    parser.add_argument("--json", action="store_true", help="muestra la tabla en JSON")
    parser.add_argument("--check", action="store_true", help="termina con 1 si algún comando no tiene docstring")
    args = parser.parse_args()

    tools = collect_tools()
    if args.check:
        undocumented = [tool.name for tool in tools if not tool.docstring]
        print("Commands without docstring: " + ", ".join(undocumented) if undocumented else "Every command has a docstring")
        sys.exit(1 if undocumented else 0)
    if args.json:
        print(json.dumps([asdict(tool) for tool in tools], indent=2, ensure_ascii=False))
        return
    if args.command:
        tool = next((tool for tool in tools if tool.name == args.command), None)
        if tool is None:
            print(f"Error: unknown command '{args.command}'. Run claude_tools to see them all.", file=sys.stderr)
            sys.exit(1)
        print_detail(tool)
        return
    if args.list or not interactive_terminal():
        print_table(tools)
        return
    try:
        run_picker(tools)
    except ImportError:
        # Sin el venv no hay questionary: se muestra la tabla, que solo usa la librería estándar
        print_table(tools)


if __name__ == "__main__":
    main()
