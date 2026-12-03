#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Muestra y gestiona los directorios a los que puede acceder Copilot CLI, agrupados por nivel de permiso.

Un directorio puede aparecer en dos sitios de `permissions`:
- `additionalDirectories`: directorios de trabajo extra (lee sin preguntar, edita según el modo de permisos).
- `allow` / `ask` / `deny`: reglas `Read(<ruta>/**)` y `Edit(<ruta>/**)`.

Las reglas de permissions.json (versionado) se muestran en solo lectura. Los cambios van a settings.machine.json,
que es solo de este equipo. Copilot CLI no lee ninguno de los dos por su cuenta: el alias `copilot` y copilot_setup
traducen las reglas a flags (--add-dir, --allow-tool, --deny-tool) y el hook PreToolUse aplica las ask y deny
(ver internal/permissions.py).

Uso:
  manage_permission_directories_copilot                            menú: ver, añadir, editar y eliminar directorios
  manage_permission_directories_copilot list                       solo muestra los directorios por nivel
  manage_permission_directories_copilot set-base-access <full|project>
                                                                   full: todo el equipo; project: solo donde abras Copilot
  manage_permission_directories_copilot --copilot-dir <ruta> ...    usa otra carpeta de configuración (por defecto ~/.copilot)
"""

import argparse
import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import _style as style

DEFAULT_COPILOT_DIR = Path.home() / ".copilot"
MACHINE_SETTINGS = "settings.machine.json"
SHARED_PERMISSIONS = "permissions.json"
RULE_LEVELS = ("allow", "ask", "deny")
ADDITIONAL = "additionalDirectories"
FULL_ACCESS_PATH = "/"
ACCESS_TOOLS = {
    "read": ("Read",),
    "edit": ("Edit",),
    "read+edit": ("Read", "Edit"),
}
# Reconoce una regla de directorio como `Read(//opt/data/**)` o `Edit(~/projects/**)`.
DIRECTORY_RULE = re.compile(r"^(Read|Edit)\((.+)/\*\*\)$")


class SettingsError(Exception):
    """Un archivo de settings no se puede leer o no es un JSON válido."""


@dataclass
class DirectoryEntry:
    """Un directorio en un nivel de permiso, tal como aparece en un archivo de settings."""
    level: str          # allow | ask | deny | additionalDirectories
    pattern: str        # ruta tal como está en los settings (`//abs`, `~/rel`, `/abs` en additionalDirectories)
    tools: tuple        # ("Read",), ("Edit",), ("Read", "Edit") o () en additionalDirectories
    source: str         # nombre del archivo de settings

    def access_label(self) -> str:
        """Etiqueta legible de las herramientas: read, edit, read+edit o working dir."""
        if self.level == ADDITIONAL:
            return "working dir"
        return "+".join(tool.lower() for tool in self.tools)


class SettingsFile:
    """Un archivo de settings de Copilot CLI y las entradas de directorios de su `permissions`."""

    def __init__(self, path: Path):
        self.path = path
        self._data = self._load()

    def _load(self) -> dict:
        """Lee el JSON. Si el archivo no existe, cuenta como unos settings vacíos válidos."""
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text())
        except json.JSONDecodeError as error:
            raise SettingsError(f"{self.path} is not valid JSON: {error}") from error

    def _permissions(self) -> dict:
        return self._data.setdefault("permissions", {})

    def entries(self) -> list[DirectoryEntry]:
        """Todas las entradas de directorios: primero additionalDirectories y después las reglas agrupadas por nivel."""
        permissions = self._data.get("permissions", {})
        found = [
            DirectoryEntry(ADDITIONAL, directory, (), self.path.name)
            for directory in permissions.get(ADDITIONAL, [])
        ]

        # Junta en una sola entrada las reglas Read y Edit de la misma ruta
        for level in RULE_LEVELS:
            tools_by_pattern: dict[str, list[str]] = {}
            for rule in permissions.get(level, []):
                match = DIRECTORY_RULE.match(rule)
                if match:
                    tools_by_pattern.setdefault(match.group(2), []).append(match.group(1))
            for pattern, tools in tools_by_pattern.items():
                ordered_tools = tuple(tool for tool in ("Read", "Edit") if tool in tools)
                found.append(DirectoryEntry(level, pattern, ordered_tools, self.path.name))
        return found

    def add(self, entry: DirectoryEntry) -> None:
        """Añade las reglas de la entrada (o el directorio adicional), saltándose las que ya están."""
        target = self._permissions().setdefault(entry.level, [])
        values = [entry.pattern] if entry.level == ADDITIONAL else [f"{tool}({entry.pattern}/**)" for tool in entry.tools]
        for value in values:
            if value not in target:
                target.append(value)

    def remove(self, entry: DirectoryEntry) -> None:
        """Quita las reglas de la entrada (o el directorio adicional). El resto de reglas no se toca."""
        target = self._permissions().get(entry.level, [])
        values = {entry.pattern} if entry.level == ADDITIONAL else {f"{tool}({entry.pattern}/**)" for tool in entry.tools}
        self._permissions()[entry.level] = [value for value in target if value not in values]

    def save(self, backup_dir: Path) -> None:
        """Hace una copia del archivo actual (si existe) y escribe el contenido nuevo."""
        if self.path.exists():
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            shutil.copy2(self.path, backup_dir / f"{self.path.name}.bak-{stamp}")
        self.path.write_text(json.dumps(self._data, indent=2, ensure_ascii=False) + "\n")


def to_rule_pattern(user_path: str) -> str:
    """
    Convierte una ruta escrita por el usuario a la sintaxis de las reglas de permisos.
    Las reglas leen `/x` como relativa al archivo de settings, así que las rutas absolutas necesitan `//x`.
    Las rutas dentro del home se escriben como `~/x` para que sirvan para cualquier usuario.
    La raíz del disco se guarda como `/`, así que su regla queda `Read(//**)`.
    """
    absolute = Path(os.path.abspath(os.path.expanduser(user_path)))
    home = Path.home()
    if absolute == Path("/"):
        return "/"
    if absolute == home:
        return "~"
    if absolute.is_relative_to(home):
        return f"~/{absolute.relative_to(home)}"
    return "/" + str(absolute)


def to_additional_directory(user_path: str) -> str:
    """additionalDirectories usa rutas absolutas normales."""
    return os.path.abspath(os.path.expanduser(user_path))


def to_display_path(entry: DirectoryEntry) -> str:
    """La ruta como la lee una persona: `//opt` -> `/opt`; `/x` en los settings de usuario -> `~/.copilot/x`."""
    pattern = entry.pattern
    if entry.level == ADDITIONAL or pattern == "/" or pattern.startswith("~") or not pattern.startswith("/"):
        return pattern
    if pattern.startswith("//"):
        return pattern[1:]
    return f"~/.copilot{pattern}"


def has_full_access(files: list[SettingsFile]) -> bool:
    """True si `/` es un directorio adicional en algún archivo de settings."""
    return any(
        entry.level == ADDITIONAL and entry.pattern == FULL_ACCESS_PATH
        for settings in files
        for entry in settings.entries()
    )


LEVEL_COLORS = {ADDITIONAL: "cyan", "allow": "green", "ask": "yellow", "deny": "red"}


def print_overview(shared: SettingsFile, machine: SettingsFile) -> None:
    """Muestra todas las entradas de directorios agrupadas por nivel, y el acceso base."""
    files = [shared, machine]
    base = "full computer (/ is an additional directory)" if has_full_access(files) else "only where Copilot is opened"
    print(style.title("Copilot CLI directory permissions"))
    print(style.label("base access", style.paint(base, "bold")))
    print(style.label("evaluation order", "deny > ask > allow (the first match wins)"))

    entries = [entry for settings in files for entry in settings.entries()]
    for level in (ADDITIONAL, *RULE_LEVELS):
        print(style.paint(f"\n{level}", "bold", LEVEL_COLORS[level]))
        rows = [
            [to_display_path(entry), entry.access_label(), style.muted(entry.source)]
            for entry in entries if entry.level == level
        ]
        print(style.table(rows) if rows else style.muted("  none"))
    print()


def set_base_access(machine: SettingsFile, mode: str, backup_dir: Path) -> None:
    """full: añade `/` a additionalDirectories en los settings del equipo. project: lo quita."""
    entry = DirectoryEntry(ADDITIONAL, FULL_ACCESS_PATH, (), machine.path.name)
    if mode == "full":
        machine.add(entry)
    else:
        machine.remove(entry)
    machine.save(backup_dir)
    print(style.success(f"Base access set to '{mode}' in {machine.path}"))


# --- Menú interactivo -------------------------------------------------------

DENY_NOTE = (
    "Note: deny rules block Copilot's file tools (Read, Edit, Write, Grep, Glob). "
    "They don't guarantee that Bash commands such as `cat` are blocked."
)
LEVEL_CHOICES = {
    "allow  - access without asking": "allow",
    "ask    - always ask before accessing": "ask",
    "deny   - never access": "deny",
    "additionalDirectories - extra working directory": ADDITIONAL,
}


def ask_entry(questionary, default_path: str = "", default_level: str | None = None) -> DirectoryEntry:
    """Pregunta la ruta, el nivel y el acceso de una entrada nueva."""
    user_path = questionary.path("Directory:", default=default_path, only_directories=True).unsafe_ask()
    level_label = next((label for label, level in LEVEL_CHOICES.items() if level == default_level), None)
    level = LEVEL_CHOICES[questionary.select("Permission level:", choices=list(LEVEL_CHOICES), default=level_label).unsafe_ask()]

    if level == ADDITIONAL:
        return DirectoryEntry(level, to_additional_directory(user_path), (), MACHINE_SETTINGS)

    access = questionary.select("Access:", choices=list(ACCESS_TOOLS), default="read+edit").unsafe_ask()
    if level == "deny":
        print(style.paint(DENY_NOTE, "yellow"))
    return DirectoryEntry(level, to_rule_pattern(user_path), ACCESS_TOOLS[access], MACHINE_SETTINGS)


def pick_machine_entry(questionary, machine: SettingsFile, message: str) -> DirectoryEntry | None:
    """Deja elegir una entrada de los settings del equipo. None si no hay ninguna."""
    entries = machine.entries()
    if not entries:
        print(style.muted(f"{MACHINE_SETTINGS} has no directory entries. Entries in {SHARED_PERMISSIONS} are edited by hand."))
        return None
    choices = [questionary.Choice(f"[{entry.level}] {to_display_path(entry)} ({entry.access_label()})", entry) for entry in entries]
    return questionary.select(message, choices=choices).unsafe_ask()


def run_interactive(shared: SettingsFile, machine: SettingsFile, backup_dir: Path) -> None:
    """Bucle del menú: muestra el resumen y después añade, edita, elimina o cambia el acceso base."""
    import questionary

    while True:
        print_overview(shared, machine)
        action = questionary.select(
            f"What do you want to do? (changes go to {MACHINE_SETTINGS})",
            choices=["Add directory", "Edit directory", "Delete directory", "Set base access", "Exit"],
        ).unsafe_ask()

        if action == "Exit":
            return

        if action == "Set base access":
            mode = questionary.select("Base access:", choices=["full", "project"]).unsafe_ask()
            set_base_access(machine, mode, backup_dir)
            continue

        if action == "Add directory":
            machine.add(ask_entry(questionary))

        elif action == "Edit directory":
            current = pick_machine_entry(questionary, machine, "Directory to edit:")
            if current is None:
                continue
            updated = ask_entry(questionary, to_display_path(current), current.level)
            machine.remove(current)
            machine.add(updated)

        elif action == "Delete directory":
            current = pick_machine_entry(questionary, machine, "Directory to delete:")
            if current is None or not questionary.confirm(f"Delete {to_display_path(current)}?").unsafe_ask():
                continue
            machine.remove(current)

        machine.save(backup_dir)
        print(style.success(f"Saved {machine.path}"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Muestra y gestiona los directorios a los que puede acceder Copilot CLI.")
    parser.add_argument("--copilot-dir", type=Path, default=DEFAULT_COPILOT_DIR, help="carpeta de configuración de Copilot (por defecto: ~/.copilot)")
    subcommands = parser.add_subparsers(dest="command")
    subcommands.add_parser("list", help="muestra los directorios por nivel de permiso y termina")
    base = subcommands.add_parser("set-base-access", help="full: todo el equipo; project: solo donde abras Copilot")
    base.add_argument("mode", choices=["full", "project"])
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    backup_dir = args.copilot_dir / "backups"

    try:
        shared = SettingsFile(args.copilot_dir / SHARED_PERMISSIONS)
        machine = SettingsFile(args.copilot_dir / MACHINE_SETTINGS)

        if args.command == "list":
            print_overview(shared, machine)
        elif args.command == "set-base-access":
            set_base_access(machine, args.mode, backup_dir)
        else:
            run_interactive(shared, machine, backup_dir)
    except SettingsError as error:
        print(style.error(str(error)), file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print(style.muted("\nCancelled. Nothing else was saved."))


if __name__ == "__main__":
    main()
