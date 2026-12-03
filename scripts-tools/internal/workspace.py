#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Utilidades del workspace que solo usa Copilot: los hooks de sesión y el desbloqueo de otros proyectos.

La configuración del workspace la gestiona el usuario con el comando manage_workspace_copilot. Este script solo la lee,
salvo los desbloqueos por sesión, que guarda en ~/.copilot/workspace-sessions/.

Uso:
  workspace.py context              hook UserPromptSubmit: pasa al contexto el resumen del workspace
                                    (solo en el primer mensaje de cada sesión)
  workspace.py guard                hook PreToolUse: bloquea ediciones en un proyecto distinto del actual
                                    (no opina sobre las instancias de sistemas instalados: deciden sus permisos)
  workspace.py unlock <ruta>        deja a Copilot editar otro proyecto en esta sesión (pide permiso al usuario)
  workspace.py lock <ruta>          lo vuelve a dejar en solo lectura

Se llama por su ruta: python3 ~/.copilot/scripts-tools/internal/workspace.py <subcomando>
Solo usa la librería estándar, así que los hooks funcionan aunque todavía no exista el venv.
"""

# Los módulos compartidos (_style, _workspace, _systems...) viven en tools/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tools"))

import argparse
from pathlib import Path

import _hooks
import _style as style
import _systems
from _permissions import tool_kind
from _paths import is_within, resolve, to_stored_path
from _workspace import (
    SESSIONS_DIR, Workspace, WorkspaceError, current_session_id, project_of, save_unlocked, unlocked_projects,
)

UNLOCK_COMMAND = "python3 ~/.copilot/scripts-tools/internal/workspace.py unlock"


# --- Hooks --------------------------------------------------------------------

def print_context(workspace: Workspace) -> None:
    """
    Hook UserPromptSubmit: el resumen se añade al contexto de Copilot en el primer mensaje de la sesión.
    No imprime nada si no hay configuración.
    """
    event = _hooks.read_event()
    if not workspace.is_configured() or not _hooks.first_time_in_session(event, "workspace"):
        return
    cwd = resolve(_hooks.event_cwd(event))
    roots = ", ".join(f"{root.path} ({root.description})" if root.description else root.path for root in workspace.roots)
    current = project_of(cwd, workspace)
    lines = [
        "Workspace of this machine (from ~/.copilot/workspace.machine.json):",
        f"- Project roots: {roots or '(none)'}",
        f"- GitHub user: {workspace.github_user or '(not set)'}",
    ]
    if workspace.repos:
        lines.append("- Repo links: " + ", ".join(f"{path} -> {repo}" for path, repo in workspace.repos.items()))
    lines.append(f"- Current project: {to_stored_path(current) if current else 'outside the project roots'}")
    lines.append("- `manage_workspace_copilot projects` lists every project with its repo and sync status.")
    lines.append("Follow the 'Working across projects' rules of the global instructions (~/.copilot/copilot-instructions.md).")
    _hooks.emit_context("\n".join(lines))


def deny(reason: str) -> None:
    _hooks.emit_decision("deny", reason)


def guard_edit(workspace: Workspace, event: _hooks.HookEvent) -> None:
    """
    Hook PreToolUse para la edición de archivos. Deniega la edición si el archivo es de un proyecto distinto
    del actual y el usuario no lo ha desbloqueado. En cualquier otro caso no dice nada (= sin opinión).
    Las instancias de sistemas instalados no cuentan como otros proyectos: sus reglas de permisos deciden.
    """
    if tool_kind(event.tool_name) != "edit":
        return
    tool_input = event.tool_input
    raw_path = tool_input.get("file_path") or tool_input.get("path") or tool_input.get("notebook_path")
    if not raw_path:
        return
    cwd = resolve(_hooks.event_cwd(event))
    target = resolve(raw_path if os.path.isabs(os.path.expanduser(raw_path)) else cwd / raw_path)

    # El estado de desbloqueo solo se cambia con `unlock`, que pide permiso al usuario
    if is_within(target, resolve(SESSIONS_DIR)):
        deny(f"This file stores which projects the user unlocked. Use `{UNLOCK_COMMAND} <path>` instead.")
        return

    if _systems.instance_containing(target) is not None:
        return

    target_project = project_of(target, workspace)
    if target_project is None or is_within(target, cwd):
        return
    current_project = project_of(cwd, workspace)
    if target_project == current_project or target_project in unlocked_projects(event.session_id):
        return

    shown = to_stored_path(target_project)
    deny(
        f"{raw_path} belongs to the project {shown}, not to the current one. Other projects are read-only. "
        f"If a change there is needed, explain it to the user and ask for permission. If they agree, "
        f"run `{UNLOCK_COMMAND} {shown}` and then follow that project's own instructions (AGENTS.md, CLAUDE.md, "
        f".github/copilot-instructions.md). "
        f"If they refuse, give them a summary of the changes you proposed so they can apply them later."
    )


def run_guard() -> None:
    """Lee el evento del hook por stdin. Un fallo aquí nunca debe bloquear el trabajo, así que deja pasar la edición y lo avisa."""
    try:
        guard_edit(Workspace(), _hooks.read_event())
    except Exception as error:  # noqa: BLE001 - el hook avisa del problema y deja pasar la edición
        print(f"workspace guard failed, edit allowed: {error}", file=sys.stderr)


# --- Acceso por sesión ---------------------------------------------------------

def change_lock(workspace: Workspace, user_path: str, unlock: bool) -> None:
    """Desbloquea o bloquea, en la sesión actual de Copilot, el proyecto que contiene `user_path`."""
    session_id = current_session_id()
    project = project_of(resolve(user_path), workspace)
    if project is None:
        raise WorkspaceError(f"{user_path} is not inside any root")
    projects = unlocked_projects(session_id)
    if unlock:
        projects.add(project)
    else:
        projects.discard(project)
    save_unlocked(session_id, projects)
    state = "editable" if unlock else "read-only"
    print(style.success(f"{to_stored_path(project)} is now {state} in this session"))


# --- Punto de entrada ----------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Hooks del workspace y desbloqueo de otros proyectos (solo para Copilot).")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("context", help="hook UserPromptSubmit: imprime el resumen del workspace para Copilot")
    commands.add_parser("guard", help="hook PreToolUse: bloquea las ediciones en otros proyectos")
    commands.add_parser("unlock", help="deja a Copilot editar otro proyecto en esta sesión").add_argument("path")
    commands.add_parser("lock", help="vuelve a dejar un proyecto en solo lectura en esta sesión").add_argument("path")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.command == "guard":
        run_guard()
        return
    try:
        workspace = Workspace()
        if args.command == "context":
            print_context(workspace)
        elif args.command in ("unlock", "lock"):
            change_lock(workspace, args.path, unlock=args.command == "unlock")
    except WorkspaceError as error:
        print(style.error(str(error)), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
