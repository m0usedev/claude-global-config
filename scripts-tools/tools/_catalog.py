"""
Catálogo de lo que trae la configuración: los comandos de scripts-tools, las utilidades internas y las skills propias.

No es un comando: lo usan copilot_tools (para la tabla y la ayuda) e internal/toolbox.py (para el contexto de cada
sesión). Lee los archivos sin ejecutarlos y solo usa la librería estándar, así que funciona desde los hooks.
"""

import ast
import re
from dataclasses import dataclass
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
INTERNAL_DIR = TOOLS_DIR.parent / "internal"
SKILLS_DIR = TOOLS_DIR.parent.parent / "skills"
IGNORED_SKILL_DIRS = {"synced"}  # skills/synced/ lo gestiona Copilot CLI, no son skills del usuario
BIN_DIR = Path.home() / ".local" / "bin"
INTERNAL = "internal"


@dataclass
class Tool:
    """Un comando de scripts-tools, descrito a partir de su archivo."""
    name: str
    path: str
    installed: str      # linked | not linked | conflict | internal (no se instala en el PATH)
    summary: str
    docstring: str
    uses_argparse: bool


@dataclass
class Skill:
    """Una skill propia de ~/.copilot/skills, descrita a partir del frontmatter de su SKILL.md."""
    name: str
    description: str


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


def describe(script: Path, internal: bool = False) -> Tool:
    source = script.read_text()
    docstring = read_docstring(source)
    # El resumen es la primera frase del primer párrafo
    paragraph = " ".join(docstring.split("\n\n", 1)[0].split())
    summary = re.split(r"(?<=[.!?])\s", paragraph, maxsplit=1)[0]
    installed = INTERNAL if internal else link_status(script)
    return Tool(script.stem, str(script), installed, summary, docstring, "argparse.ArgumentParser(" in source)


def collect_tools() -> list[Tool]:
    """Los comandos para el usuario: los scripts de tools/ que no empiezan por `_` (esos son módulos compartidos)."""
    return [describe(script) for script in sorted(TOOLS_DIR.glob("[!_]*.py"))]


def collect_internal() -> list[Tool]:
    """Las utilidades que solo usan Copilot, los hooks y las skills de los sistemas (scripts-tools/internal)."""
    return [describe(script, internal=True) for script in sorted(INTERNAL_DIR.glob("[!_]*.py"))]


def read_frontmatter(text: str) -> dict[str, str]:
    """Campos `clave: valor` de una sola línea del frontmatter YAML. Basta para name y description, sin depender de PyYAML."""
    match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not match:
        return {}
    fields = {}
    for line in match.group(1).splitlines():
        key, separator, value = line.partition(":")
        if separator and key and not key[0].isspace():
            fields[key.strip()] = value.strip().strip("\"'")
    return fields


def collect_skills() -> list[Skill]:
    """Las skills propias: una carpeta con SKILL.md por skill. Sin `name` en el frontmatter, vale el nombre de la carpeta."""
    skills = []
    for skill_file in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        if skill_file.parent.name in IGNORED_SKILL_DIRS:
            continue
        fields = read_frontmatter(skill_file.read_text())
        skills.append(Skill(fields.get("name") or skill_file.parent.name, fields.get("description", "")))
    return skills
