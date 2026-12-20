"""
Lógica compartida del workspace: carpetas raíz, repos asociados, a qué proyecto pertenece una ruta y desbloqueos por sesión.

No es un comando: lo usan manage_workspace_copilot (el comando para el usuario) e internal/workspace.py (los hooks y el
desbloqueo de proyectos que usa Copilot). Solo usa la librería estándar, porque los hooks tienen que funcionar sin el venv.
"""

import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from _paths import is_within, resolve, to_stored_path

COPILOT_DIR = Path.home() / ".copilot"
WORKSPACE_FILE = COPILOT_DIR / "workspace.machine.json"
SESSIONS_DIR = COPILOT_DIR / "workspace-sessions"
SESSION_MAX_AGE_SECONDS = 7 * 24 * 3600
PROJECT_MARKERS = (".git", ".github", ".claude")


class WorkspaceError(Exception):
    """El archivo del workspace no se puede leer o un comando ha recibido datos no válidos."""


@dataclass
class Root:
    """Una carpeta que contiene proyectos, organizados de cualquier forma."""
    path: str           # tal como se guarda: `~/x` o absoluta
    description: str = ""

    def resolved(self) -> Path:
        return resolve(self.path)


# --- Archivo del workspace -----------------------------------------------------

class Workspace:
    """Las carpetas raíz, el usuario de GitHub y los repos asociados guardados en workspace.machine.json."""

    def __init__(self, path: Path = WORKSPACE_FILE):
        self.path = path
        data = self._load()
        self.github_user: str = data.get("github_user", "")
        self.roots: list[Root] = [Root(**root) for root in data.get("roots", [])]
        self.repos: dict[str, str] = data.get("repos", {})

    def _load(self) -> dict:
        """Si el archivo no existe, el workspace está vacío."""
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text())
        except json.JSONDecodeError as error:
            raise WorkspaceError(f"{self.path} is not valid JSON: {error}") from error

    def is_configured(self) -> bool:
        return bool(self.roots or self.github_user or self.repos)

    def save(self) -> None:
        data = {
            "github_user": self.github_user,
            "roots": [{"path": root.path, "description": root.description} for root in self.roots],
            "repos": self.repos,
        }
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    def find_root(self, path: Path) -> Root | None:
        """La carpeta raíz más profunda que contiene `path`, o None si está fuera de todas."""
        containing = [root for root in self.roots if is_within(path, root.resolved())]
        return max(containing, key=lambda root: len(root.resolved().parts), default=None)

    def linked_repo(self, project: Path) -> str:
        """Repo asociado al propio proyecto o, si no hay, a la carpeta padre asociada más cercana (por ejemplo su raíz)."""
        links = {resolve(path): repo for path, repo in self.repos.items()}
        for candidate in (project, *project.parents):
            if candidate in links:
                return links[candidate]
        return ""


def project_of(path: Path, workspace: Workspace) -> Path | None:
    """
    Proyecto al que pertenece una ruta, o None si está fuera de todas las carpetas raíz.
    Subiendo desde la ruta, el proyecto es la primera carpeta con una marca de proyecto (.git, .github o .claude)
    o con un repo asociado. Si no hay ninguna antes de llegar a la raíz, el proyecto es la carpeta de primer
    nivel de la raíz que contiene la ruta (o la propia raíz para los archivos que están directamente en ella).
    """
    root = workspace.find_root(path)
    if root is None:
        return None
    root_path = root.resolved()
    linked = {resolve(linked_path) for linked_path in workspace.repos}

    start = path if path.is_dir() else path.parent
    for candidate in (start, *start.parents):
        if candidate == root_path or not candidate.is_relative_to(root_path):
            break
        if candidate in linked or any((candidate / marker).exists() for marker in PROJECT_MARKERS):
            return candidate

    relative = path.relative_to(root_path)
    if len(relative.parts) <= 1 and not path.is_dir():
        return root_path
    return root_path / relative.parts[0] if relative.parts else root_path


# --- Repo de un proyecto ------------------------------------------------------

def git_output(folder: Path, *args: str, timeout: int = 20) -> str:
    """Salida de un comando git en `folder`, o un texto vacío si falla (no es un repo, no hay git...)."""
    try:
        result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def repo_name(text: str) -> str:
    """`owner/repo` a partir de una URL de GitHub (https o ssh) o del propio `owner/repo`; otro texto, tal cual."""
    text = text.strip()
    if "github.com" in text:
        text = text.split("github.com", 1)[1].lstrip(":/")
    return text.removesuffix(".git").strip("/")


def origin_repo(project: Path) -> str:
    """`owner/repo` sacado de la URL de origin si apunta a GitHub; si no, la URL tal cual; vacío sin origin."""
    url = git_output(project, "remote", "get-url", "origin")
    return repo_name(url) if url else ""


def project_repo(project: Path, workspace: Workspace) -> str:
    """El repo de un proyecto: su propia asociación, después su origin y por último la heredada de una carpeta padre."""
    return workspace.repos.get(to_stored_path(project), "") or origin_repo(project) or workspace.linked_repo(project)


def project_here(path: Path, workspace: Workspace | None = None) -> tuple[Path, str] | None:
    """
    El proyecto de código de una carpeta y su repo: el del workspace si la carpeta está en una de sus raíces; si no,
    el repo git que la contiene. None si no está en ningún proyecto.
    """
    if workspace is None:
        try:
            workspace = Workspace()
        except WorkspaceError:  # un workspace roto no debe impedir saber el proyecto por git
            workspace = None
    project = project_of(path, workspace) if workspace else None
    if project is None:
        top = git_output(path if path.is_dir() else path.parent, "rev-parse", "--show-toplevel")
        project = Path(top) if top else None
    if project is None:
        return None
    return project, (project_repo(project, workspace) if workspace else origin_repo(project))


# --- Desbloqueos por sesión ----------------------------------------------------

def session_file(session_id: str) -> Path:
    return SESSIONS_DIR / f"{session_id}.json"


def unlocked_projects(session_id: str) -> set[Path]:
    """Proyectos que el usuario ha dejado editar a Copilot en esta sesión."""
    file = session_file(session_id)
    if not session_id or not file.exists():
        return set()
    return {Path(path) for path in json.loads(file.read_text())}


def save_unlocked(session_id: str, projects: set[Path]) -> None:
    """Guarda los proyectos desbloqueados de la sesión y borra los archivos de sesiones de hace más de una semana."""
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    session_file(session_id).write_text(json.dumps(sorted(str(project) for project in projects), indent=2) + "\n")
    for old in SESSIONS_DIR.glob("*.json"):
        if time.time() - old.stat().st_mtime > SESSION_MAX_AGE_SECONDS:
            old.unlink()


def current_session_id() -> str:
    """Copilot CLI pasa el id de la sesión a los comandos que ejecuta el agente (COPILOT_AGENT_SESSION_ID)."""
    session_id = os.environ.get("COPILOT_AGENT_SESSION_ID", "")
    if not session_id:
        raise WorkspaceError("COPILOT_AGENT_SESSION_ID is not set: unlock and lock only work from inside a Copilot session.")
    return session_id
