#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Configura dónde están tus proyectos y a qué repos de GitHub corresponden, para que Copilot los encuentre y se mueva entre ellos.

La configuración se guarda en ~/.copilot/workspace.machine.json (no se versiona, es de este equipo).
Al añadir una carpeta raíz también se añade a `additionalDirectories` de settings.machine.json, para que Copilot la lea sin preguntar.

Uso:
  manage_workspace_copilot                                  menú guiado: muestra la configuración actual y permite
                                                            añadir, editar y quitar carpetas raíz, el usuario de GitHub y los repos
  manage_workspace_copilot list                             solo muestra la configuración
  manage_workspace_copilot projects [--fetch]               lista los proyectos de las carpetas raíz, su estado respecto al remoto
                                                    y su término del catálogo de proyectos, si hay sistemas con catálogos

Sin el menú (para scripts, y para Copilot, que no puede manejar el menú):
  manage_workspace_copilot add-root <ruta> [--description TEXTO]
  manage_workspace_copilot remove-root <ruta>
  manage_workspace_copilot set-github <usuario>             tu usuario de GitHub (para buscar tus repos)
  manage_workspace_copilot link <ruta> <owner/repo>         asocia un proyecto (o una carpeta raíz entera) a un repo de GitHub
  manage_workspace_copilot unlink <ruta>

Lo que solo usa Copilot (los hooks y el desbloqueo de otros proyectos) está en scripts-tools/internal/workspace.py.
Ver: copilot_tools --internal
"""

import argparse
import os
import sys
from pathlib import Path

import _style as style
from _paths import is_within, resolve, to_stored_path
from _workspace import COPILOT_DIR, Root, Workspace, WorkspaceError, git_output, origin_repo, project_repo

# Carpetas que nunca son un proyecto en sí y que son costosas de recorrer
SKIPPED_DIRS = {"node_modules", "venv", ".venv", "__pycache__", "dist", "build", "target", ".cache"}
SCAN_MAX_DEPTH = 4


# --- Utilidades de git ---------------------------------------------------------

def sync_status(project: Path, fetch: bool) -> str:
    """Rama y cuánto se separa de su upstream, por ejemplo `main ↑1 ↓3` (por delante en amarillo, por detrás en rojo)."""
    if fetch:
        git_output(project, "fetch", "--quiet", timeout=60)
    branch = style.paint(git_output(project, "branch", "--show-current") or "detached", "cyan")
    counts = git_output(project, "rev-list", "--left-right", "--count", "HEAD...@{u}")
    if not counts:
        return f"{branch} {style.muted('no upstream')}"
    ahead, behind = (int(count) for count in counts.split())
    if not ahead and not behind:
        return f"{branch} {style.paint('in sync', 'green')}"
    parts = [style.paint(f"↑{ahead}", "yellow") if ahead else "", style.paint(f"↓{behind} behind", "red", "bold") if behind else ""]
    return f"{branch} " + " ".join(part for part in parts if part)


def find_projects(workspace: Workspace) -> list[Path]:
    """Repos git y carpetas asociadas dentro de cada carpeta raíz, hasta SCAN_MAX_DEPTH niveles de profundidad."""
    found: set[Path] = {resolve(path) for path in workspace.repos if workspace.find_root(resolve(path))}
    for root in workspace.roots:
        base = root.resolved()
        for directory, subdirs, _ in os.walk(base):
            current = Path(directory)
            if (current / ".git").exists() and current != base:
                found.add(current)
                subdirs.clear()
                continue
            depth = len(current.relative_to(base).parts)
            subdirs[:] = [] if depth >= SCAN_MAX_DEPTH else [
                name for name in subdirs if not name.startswith(".") and name not in SKIPPED_DIRS
            ]
    return sorted(found)


# --- Comandos: configuración ---------------------------------------------------

def print_overview(workspace: Workspace) -> None:
    """Configuración actual: usuario de GitHub, carpetas raíz con cuántos proyectos tiene cada una y repos asociados."""
    projects = find_projects(workspace)
    print(style.title("Workspace"))
    print(style.label("GitHub user", style.paint(workspace.github_user, "bold") if workspace.github_user else style.muted("not set")))
    print(style.label("file", style.muted(to_stored_path(workspace.path))))

    print(style.section("Root folders"))
    rows = []
    for root in workspace.roots:
        if root.resolved().is_dir():
            count = sum(1 for project in projects if is_within(project, root.resolved()))
            rows.append([style.symbol("ok"), style.paint(root.path, "bold"), f"{count} git project{'s' if count != 1 else ''}", style.muted(root.description)])
        else:
            rows.append([style.symbol("warning"), style.paint(root.path, "bold"), style.paint("not found", "yellow"), style.muted(root.description)])
    print(style.table(rows) if rows else style.muted("  none yet"))

    print(style.section("Repo links"))
    rows = [
        [style.symbol("ok" if resolve(path).is_dir() else "warning"), path, style.muted("→"), style.paint(repo, "cyan")]
        for path, repo in workspace.repos.items()
    ]
    print(style.table(rows) if rows else style.muted("  none"))
    print()


def update_additional_directory(path: Path, add: bool) -> None:
    """Añade o quita una carpeta raíz en settings.machine.json, para que Copilot la lea sin preguntar."""
    from manage_permission_directories_copilot import ADDITIONAL, DirectoryEntry, MACHINE_SETTINGS, SettingsFile

    machine = SettingsFile(COPILOT_DIR / MACHINE_SETTINGS)
    entry = DirectoryEntry(ADDITIONAL, str(path), (), MACHINE_SETTINGS)
    if add:
        machine.add(entry)
    else:
        machine.remove(entry)
    machine.save(COPILOT_DIR / "backups")


def add_root(workspace: Workspace, user_path: str, description: str) -> None:
    path = resolve(user_path)
    if not path.is_dir():
        raise WorkspaceError(f"{path} is not a directory")
    stored = to_stored_path(path)
    workspace.roots = [root for root in workspace.roots if root.resolved() != path]
    workspace.roots.append(Root(stored, description))
    workspace.save()
    update_additional_directory(path, add=True)
    print(style.success(f"Added root {stored}") + style.muted("  (Copilot can read it without asking)"))


def remove_root(workspace: Workspace, user_path: str) -> None:
    path = resolve(user_path)
    remaining = [root for root in workspace.roots if root.resolved() != path]
    if len(remaining) == len(workspace.roots):
        raise WorkspaceError(f"{to_stored_path(path)} is not a root")
    workspace.roots = remaining
    workspace.save()
    update_additional_directory(path, add=False)
    print(style.success(f"Removed root {to_stored_path(path)}"))


def edit_root(workspace: Workspace, root: Root, user_path: str, description: str) -> None:
    """Cambia la ruta o la descripción de una carpeta raíz, y mueve su entrada de additionalDirectories si cambia la ruta."""
    new_path = resolve(user_path)
    if not new_path.is_dir():
        raise WorkspaceError(f"{new_path} is not a directory")
    old_path = root.resolved()
    root.path, root.description = to_stored_path(new_path), description
    workspace.save()
    if new_path != old_path:
        update_additional_directory(old_path, add=False)
        update_additional_directory(new_path, add=True)
    print(style.success(f"Updated root {root.path}"))


def link_repo(workspace: Workspace, user_path: str, repo: str) -> None:
    if repo.count("/") != 1:
        raise WorkspaceError(f"'{repo}' is not in owner/repo format")
    workspace.repos[to_stored_path(user_path)] = repo
    workspace.save()
    print(style.success(f"Linked {to_stored_path(user_path)} → {repo}"))


def unlink_repo(workspace: Workspace, user_path: str) -> None:
    if workspace.repos.pop(to_stored_path(user_path), None) is None:
        raise WorkspaceError(f"{to_stored_path(user_path)} has no linked repo")
    workspace.save()
    print(style.success(f"Unlinked {to_stored_path(user_path)}"))


def catalog_term(catalogs: list, project: Path, repo: str) -> str:
    """El término del proyecto en los catálogos de los vaults instalados (`Proyectos/CRM`), o un aviso si no tiene."""
    for catalog in catalogs:
        term, _ = catalog.project_term(project, repo)
        if term:
            return style.paint(f"{term.parent.name}/{term.stem}", "green")
    return style.paint("no catalog term", "yellow")


def print_projects(workspace: Workspace, fetch: bool) -> None:
    """
    Todos los proyectos de las carpetas raíz con su repo (asociado u origin), su estado respecto al remoto y, si hay
    sistemas instalados con catálogos, su término del catálogo de proyectos.
    """
    from _shared_catalogs import registered_catalogs  # solo hace falta aquí

    catalogs = registered_catalogs()
    print(style.section("Projects"))
    rows = []
    for project in find_projects(workspace):
        # Gana su propia asociación, después su origin y por último la heredada de una carpeta padre (por ejemplo una raíz entera)
        repo = project_repo(project, workspace)
        status = sync_status(project, fetch) if (project / ".git").exists() else style.muted("not a git repo")
        row = [style.paint(to_stored_path(project), "bold"), style.paint(repo, "cyan") if repo else style.muted("no repo"), status]
        rows.append(row + ([catalog_term(catalogs, project, repo)] if catalogs else []))
    print(style.table(rows) if rows else style.muted("  no projects found under the roots"))
    print()


# --- Menú interactivo ----------------------------------------------------------

OTHER_FOLDER = "Other folder..."
REPO_FORMAT = "owner/repo"


def valid_repo(value: str) -> bool | str:
    """Validador de questionary: True o el mensaje que hay que mostrar."""
    return value.count("/") == 1 and all(value.split("/")) or f"Use the {REPO_FORMAT} format"


PATH_HINT = "(Tab or / to autocomplete)"
TYPE_PATH = "Type a path..."


def count_git_projects(folder: Path, max_depth: int = 3) -> int:
    """Repos git dentro de `folder`, hasta `max_depth` niveles, sin entrar en un repo ni en carpetas pesadas."""
    count = 0
    for directory, subdirs, _ in os.walk(folder):
        current = Path(directory)
        if (current / ".git").exists():
            count += 1
            subdirs.clear()
            continue
        depth = len(current.relative_to(folder).parts)
        subdirs[:] = [] if depth >= max_depth else [
            name for name in subdirs if not name.startswith(".") and name not in SKIPPED_DIRS
        ]
    return count


def suggest_roots(workspace: Workspace) -> list[tuple[Path, int]]:
    """Carpetas del home que tienen proyectos git y todavía no son carpetas raíz, primero las que tienen más."""
    configured = {root.resolved() for root in workspace.roots}
    candidates = [
        folder for folder in Path.home().iterdir()
        if folder.is_dir() and not folder.name.startswith(".") and folder.name not in SKIPPED_DIRS
        and resolve(folder) not in configured and not (folder / ".git").exists()
    ]
    counted = [(folder, count_git_projects(folder)) for folder in candidates]
    return sorted((pair for pair in counted if pair[1]), key=lambda pair: -pair[1])


def folder_validator(taken_roots: set[Path]):
    """Validador que se comprueba con cada tecla: la carpeta tiene que existir y no ser una de `taken_roots`."""
    def validate(text: str) -> bool | str:
        if not text.strip():
            return "Type a folder"
        path = resolve(text)
        if not path.is_dir():
            return f"{text} is not an existing folder"
        if path in taken_roots:
            return f"{to_stored_path(path)} is already a root"
        return True
    return validate


def ask_folder(questionary, message: str, default: str, validate) -> str:
    """Pregunta de ruta con autocompletado de carpetas y validación mientras se escribe."""
    return questionary.path(f"{message} {PATH_HINT}", default=default, only_directories=True, validate=validate).unsafe_ask()


def ask_root_fields(questionary, workspace: Workspace, path: str = "", description: str = "") -> tuple[str, str]:
    """
    Pregunta la carpeta y una descripción corta de una carpeta raíz. Al añadir (sin ruta actual), primero ofrece
    las carpetas del home con proyectos git; la elegida queda escrita en la pregunta de la ruta para poder afinarla.
    """
    current_root = resolve(path) if path else None
    taken_roots = {root.resolved() for root in workspace.roots} - {current_root}
    if not path:
        options = {f"{to_stored_path(folder)}  ({count} git project{'s' if count != 1 else ''})": f"{to_stored_path(folder)}/" for folder, count in suggest_roots(workspace)}
        if options:
            options[TYPE_PATH] = ""
            path = questionary.select("Suggested folders:", choices=list(options)).unsafe_ask()
            path = options[path]
    path = ask_folder(questionary, "Folder that contains projects:", path, folder_validator(taken_roots))
    description = questionary.text("Description (optional, e.g. work, personal):", default=description).unsafe_ask()
    return path, description


def pick(questionary, message: str, options: dict[str, object]):
    """Elige una de `options` (etiqueta -> valor). None si no hay nada que elegir o el usuario vuelve atrás."""
    if not options:
        print(style.muted("  Nothing to choose from yet."))
        return None
    labels = [*options, "← Back"]
    label = questionary.select(message, choices=labels).unsafe_ask()
    return options.get(label)


def ask_project_folder(questionary, workspace: Workspace) -> str | None:
    """Elige un proyecto de las carpetas raíz, una carpeta raíz, o escribe cualquier otra carpeta."""
    options: dict[str, object] = {f"{to_stored_path(project)}  (project)": str(project) for project in find_projects(workspace)}
    options.update({f"{root.path}  (whole root)": root.path for root in workspace.roots})
    options[OTHER_FOLDER] = OTHER_FOLDER
    folder = pick(questionary, "Folder to link:", options)
    if folder == OTHER_FOLDER:
        return ask_folder(questionary, "Folder:", "", folder_validator(taken_roots=set()))
    return folder


def suggest_repo(workspace: Workspace, folder: str) -> str:
    """Repo que se propone para una carpeta: su origin de GitHub, o si no <usuario de github>/<nombre de la carpeta>."""
    path = resolve(folder)
    origin = origin_repo(path) if (path / ".git").exists() else ""
    if origin.count("/") == 1 and "://" not in origin and "@" not in origin:
        return origin
    return f"{workspace.github_user}/{path.name}" if workspace.github_user else ""


def menu_add_root(questionary, workspace: Workspace) -> None:
    path, description = ask_root_fields(questionary, workspace)
    add_root(workspace, path, description)


def menu_edit_root(questionary, workspace: Workspace) -> None:
    root = pick(questionary, "Root to edit:", {f"{root.path}  {root.description}": root for root in workspace.roots})
    if root is not None:
        edit_root(workspace, root, *ask_root_fields(questionary, workspace, root.path, root.description))


def menu_remove_root(questionary, workspace: Workspace) -> None:
    root = pick(questionary, "Root to remove:", {f"{root.path}  {root.description}": root for root in workspace.roots})
    if root is not None and questionary.confirm(f"Remove {root.path}? (its projects are not touched)").unsafe_ask():
        remove_root(workspace, root.path)


def menu_set_github(questionary, workspace: Workspace) -> None:
    user = questionary.text("GitHub user:", default=workspace.github_user).unsafe_ask().strip()
    workspace.github_user = user
    workspace.save()
    print(style.success(f"GitHub user set to {user or '(none)'}"))


def menu_link_repo(questionary, workspace: Workspace) -> None:
    folder = ask_project_folder(questionary, workspace)
    if folder is None:
        return
    current = workspace.repos.get(to_stored_path(folder), "")
    repo = questionary.text(f"GitHub repo ({REPO_FORMAT}):", default=current or suggest_repo(workspace, folder),
                            validate=valid_repo).unsafe_ask()
    link_repo(workspace, folder, repo.strip())


def menu_edit_link(questionary, workspace: Workspace) -> None:
    path = pick(questionary, "Link to edit:", {f"{path} -> {repo}": path for path, repo in workspace.repos.items()})
    if path is not None:
        repo = questionary.text(f"GitHub repo ({REPO_FORMAT}):", default=workspace.repos[path], validate=valid_repo).unsafe_ask()
        link_repo(workspace, path, repo.strip())


def menu_remove_link(questionary, workspace: Workspace) -> None:
    path = pick(questionary, "Link to remove:", {f"{path} -> {repo}": path for path, repo in workspace.repos.items()})
    if path is not None and questionary.confirm(f"Remove the link of {path}?").unsafe_ask():
        unlink_repo(workspace, path)


def menu_show_projects(questionary, workspace: Workspace) -> None:
    fetch = questionary.confirm("Run git fetch first to compare with GitHub? (slower)", default=False).unsafe_ask()
    print()
    print_projects(workspace, fetch)


MENU_ACTIONS = {
    "Add root folder": menu_add_root,
    "Edit root folder": menu_edit_root,
    "Remove root folder": menu_remove_root,
    "Set GitHub user": menu_set_github,
    "Link a folder to a GitHub repo": menu_link_repo,
    "Edit repo link": menu_edit_link,
    "Remove repo link": menu_remove_link,
    "Show projects and sync status": menu_show_projects,
}


def run_interactive() -> None:
    """Bucle del menú: muestra la configuración, ejecuta la acción elegida y repite. Un dato no válido no cierra el menú."""
    import questionary

    while True:
        workspace = Workspace()
        print_overview(workspace)
        if not workspace.roots:
            print(style.hint("start by adding the folders that contain your projects") + "\n")
        action = questionary.select("What do you want to do?", choices=[*MENU_ACTIONS, "Exit"]).unsafe_ask()
        if action == "Exit":
            return
        try:
            MENU_ACTIONS[action](questionary, workspace)
        except WorkspaceError as error:
            print(style.error(str(error)))


# --- Punto de entrada ----------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Configura tus carpetas de proyectos y repos de GitHub para Copilot.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("list", help="solo muestra la configuración (sin argumentos se abre el menú guiado)")
    add = commands.add_parser("add-root", help="añade una carpeta que contiene proyectos")
    add.add_argument("path")
    add.add_argument("--description", default="", help="qué contiene la carpeta, por ejemplo 'trabajo' o 'personal'")
    commands.add_parser("remove-root", help="quita una carpeta raíz").add_argument("path")
    commands.add_parser("set-github", help="fija tu usuario de GitHub").add_argument("user")
    link = commands.add_parser("link", help="asocia un proyecto o una carpeta raíz a un repo de GitHub")
    link.add_argument("path")
    link.add_argument("repo", help="owner/repo")
    commands.add_parser("unlink", help="quita la asociación con un repo").add_argument("path")
    projects = commands.add_parser("projects", help="lista los proyectos de las carpetas raíz")
    projects.add_argument("--fetch", action="store_true", help="hace git fetch en cada proyecto antes de compararlo con su upstream")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        if args.command is None:
            run_interactive()
            return
        workspace = Workspace()
        if args.command == "list":
            print_overview(workspace)
        elif args.command == "add-root":
            add_root(workspace, args.path, args.description)
        elif args.command == "remove-root":
            remove_root(workspace, args.path)
        elif args.command == "set-github":
            workspace.github_user = args.user
            workspace.save()
            print(style.success(f"GitHub user set to {args.user}"))
        elif args.command == "link":
            link_repo(workspace, args.path, args.repo)
        elif args.command == "unlink":
            unlink_repo(workspace, args.path)
        elif args.command == "projects":
            print_projects(workspace, args.fetch)
    except KeyboardInterrupt:
        print("\nCancelled. Changes made before were already saved.")
    except WorkspaceError as error:
        print(style.error(str(error)), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
