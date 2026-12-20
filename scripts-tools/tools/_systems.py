"""
Lógica compartida de los sistemas instalables: catálogo, manifiestos, registro del equipo, instancias y migraciones.

Un sistema es un plugin de Copilot CLI dentro de ~/.copilot/systems/<id> (la lógica) más una o varias instancias
fuera del repo (los datos, normalmente un vault de Obsidian). El registro del equipo dice dónde está cada instancia;
la versión de los datos se guarda en la propia instancia, así viaja con ella si el vault se sincroniza entre equipos.

No es un comando: lo usan internal/systems.py, internal/workspace.py (hook guard) y check_copilot_config.
Solo usa la librería estándar, porque lo usan los hooks.
"""

import json
import os
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from _paths import is_within, resolve, to_stored_path

COPILOT_DIR = Path.home() / ".copilot"
# El catálogo se puede cambiar con COPILOT_SYSTEMS_DIR, solo para pruebas
SYSTEMS_DIR = Path(os.environ.get("COPILOT_SYSTEMS_DIR") or COPILOT_DIR / "systems")
REGISTRY_FILE = COPILOT_DIR / "systems.machine.json"
ENABLED_DIR = COPILOT_DIR / "systems-enabled"
MANIFEST_FILE = "system.json"
REQUIRED_KEYS = ("id", "name", "version", "context")
INSTANCE_DIR = Path(".claude")
INSTANCE_RULES_FILE = INSTANCE_DIR / "CLAUDE.md"
MIGRATION_DOC = "MIGRATION.md"
MIGRATION_SCRIPT = "migrate.py"
VERSION_FORMAT = re.compile(r"^\d+\.\d+\.\d+$")
# Rutas habituales de Obsidian cuando no está en el PATH (Flatpak, Snap, macOS)
OBSIDIAN_PATHS = (
    Path("/var/lib/flatpak/exports/bin/md.obsidian.Obsidian"),
    Path.home() / ".local/share/flatpak/exports/bin/md.obsidian.Obsidian",
    Path("/snap/bin/obsidian"),
    Path("/Applications/Obsidian.app"),
)


class SystemsError(Exception):
    """Un manifiesto, el registro o una instancia no se pueden leer, o una operación ha recibido datos no válidos."""


# --- Utilidades de archivos y versiones ------------------------------------------

def read_json(path: Path) -> dict:
    """Contenido JSON de un archivo. Lanza SystemsError si no es válido."""
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as error:
        raise SystemsError(f"{path} is not valid JSON: {error}") from error


# Líneas que necesita el .gitattributes de un vault: saltos de línea iguales desde Linux, WSL y Windows, y las huellas
# de las notas revisadas unidas línea a línea cuando dos equipos las cambian a la vez
GITATTRIBUTES_LINES = ("* text=auto eol=lf", ".claude/note-hashes.txt merge=union")


def missing_gitattributes(path: Path) -> list[str]:
    """Las líneas de GITATTRIBUTES_LINES que faltan en el .gitattributes de `path`."""
    file = path / ".gitattributes"
    present = set(file.read_text().splitlines()) if file.exists() else set()
    return [line for line in GITATTRIBUTES_LINES if line not in present]


def add_gitattributes(path: Path) -> list[str]:
    """Añade al .gitattributes de `path` las líneas que le faltan. Devuelve las añadidas."""
    missing = missing_gitattributes(path)
    if missing:
        file = path / ".gitattributes"
        current = file.read_text() if file.exists() else ""
        separator = "" if not current or current.endswith("\n") else "\n"
        file.write_text(current + separator + "\n".join(missing) + "\n")
    return missing


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def parse_version(text: str) -> tuple[int, ...]:
    """Versión `X.Y.Z` como tupla comparable. Lanza SystemsError si no tiene ese formato."""
    if not VERSION_FORMAT.match(text):
        raise SystemsError(f"'{text}' is not a valid version (expected X.Y.Z)")
    return tuple(int(part) for part in text.split("."))


# --- Catálogo y manifiestos --------------------------------------------------------

@dataclass
class Migration:
    """Cambios que hay que aplicar a una instancia para llevarla a `version`. Vive en migrations/<version>/."""
    version: str
    path: Path

    @property
    def doc(self) -> Path:
        return self.path / MIGRATION_DOC

    @property
    def script(self) -> Path | None:
        """migrate.py si la migración es mecánica; None si la tiene que hacer Copilot siguiendo MIGRATION.md."""
        script = self.path / MIGRATION_SCRIPT
        return script if script.exists() else None


@dataclass
class Manifest:
    """El system.json de un sistema: lo que necesita, lo que pregunta al instalarse y cómo se presenta a Copilot."""
    root: Path
    id: str
    name: str
    version: str
    description: str
    requires: dict
    integrates_with: list
    instance: dict
    options: dict
    permissions: dict
    context: str
    scaffold: dict          # carpetas y archivos que se crean en la instancia al instalar
    post_install: list      # comandos del sistema que se ejecutan después de instalar y de configure
    context_command: str    # comando del sistema que añade líneas al contexto de inicio de sesión

    @classmethod
    def load(cls, root: Path) -> "Manifest":
        data = read_json(root / MANIFEST_FILE)
        missing = [key for key in REQUIRED_KEYS if key not in data]
        if missing:
            raise SystemsError(f"{root / MANIFEST_FILE} is missing: {', '.join(missing)}")
        parse_version(data["version"])
        return cls(
            root=root, id=data["id"], name=data["name"], version=data["version"],
            description=data.get("description", ""), requires=data.get("requires", {}),
            integrates_with=data.get("integrates_with", []), instance=data.get("instance", {}),
            options=data.get("options", {}), permissions=data.get("permissions", {}), context=data["context"],
            scaffold=data.get("scaffold", {}), post_install=data.get("post_install", []),
            context_command=data.get("context_command", ""),
        )

    def locales(self) -> list[str]:
        """Idiomas disponibles: un archivo locales/<idioma>.json por idioma."""
        return sorted(path.stem for path in (self.root / "locales").glob("*.json"))

    def locale(self, language: str) -> dict:
        path = self.root / "locales" / f"{language}.json"
        if not path.exists():
            raise SystemsError(f"{self.id} has no locale '{language}'. Available: {', '.join(self.locales()) or 'none'}")
        return read_json(path)

    def template(self, name: str) -> str:
        path = self.root / "templates" / name
        if not path.exists():
            raise SystemsError(f"{self.id} has no template '{name}'")
        return path.read_text()

    def migrations(self) -> list[Migration]:
        """Migraciones del sistema ordenadas por versión. Cada carpeta de migrations/ se llama como su versión."""
        folder = self.root / "migrations"
        found = [Migration(path.name, path) for path in folder.iterdir() if path.is_dir()] if folder.is_dir() else []
        return sorted(found, key=lambda migration: parse_version(migration.version))

    def pending_migrations(self, instance_version: str) -> list[Migration]:
        """Migraciones posteriores a la versión de la instancia y hasta la versión disponible del sistema."""
        current, latest = parse_version(instance_version), parse_version(self.version)
        return [migration for migration in self.migrations() if current < parse_version(migration.version) <= latest]


def available_systems() -> dict[str, Manifest]:
    """Sistemas del catálogo por id. Una carpeta sin system.json no es un sistema."""
    if not SYSTEMS_DIR.is_dir():
        return {}
    manifests = [Manifest.load(folder) for folder in sorted(SYSTEMS_DIR.iterdir()) if (folder / MANIFEST_FILE).is_file()]
    return {manifest.id: manifest for manifest in manifests}


def load_system(system_id: str) -> Manifest:
    systems = available_systems()
    if system_id not in systems:
        raise SystemsError(f"unknown system '{system_id}'. Available: {', '.join(systems) or 'none'}")
    return systems[system_id]


# --- Registro del equipo ----------------------------------------------------------

@dataclass
class RegisteredInstance:
    """Una instancia de un sistema en este equipo, tal como se guarda en el registro."""
    path: str           # `~/x` o absoluta
    description: str = ""

    def resolved(self) -> Path:
        return resolve(self.path)


class Registry:
    """Qué sistemas están instalados en este equipo y dónde está cada instancia (systems.machine.json, no versionado)."""

    def __init__(self, path: Path = REGISTRY_FILE):
        self.path = path
        data = read_json(path) if path.exists() else {}
        self._systems: dict[str, list[RegisteredInstance]] = {
            system_id: [RegisteredInstance(**instance) for instance in entry.get("instances", [])]
            for system_id, entry in data.get("systems", {}).items()
        }

    def installed_ids(self) -> list[str]:
        return [system_id for system_id, instances in self._systems.items() if instances]

    def instances(self, system_id: str) -> list[RegisteredInstance]:
        return list(self._systems.get(system_id, []))

    def find(self, system_id: str, path: Path) -> RegisteredInstance | None:
        """La instancia registrada en `path`, o None si el sistema no tiene ninguna ahí."""
        return next((instance for instance in self.instances(system_id) if instance.resolved() == path), None)

    def add(self, system_id: str, path: Path, description: str) -> None:
        self._systems.setdefault(system_id, []).append(RegisteredInstance(to_stored_path(path), description))

    def remove(self, system_id: str, path: Path) -> None:
        remaining = [instance for instance in self.instances(system_id) if instance.resolved() != path]
        if remaining:
            self._systems[system_id] = remaining
        else:
            self._systems.pop(system_id, None)

    def save(self) -> None:
        data = {"systems": {
            system_id: {"instances": [asdict(instance) for instance in instances]}
            for system_id, instances in self._systems.items()
        }}
        write_json(self.path, data)


# --- Instancias --------------------------------------------------------------------

def instance_config_path(instance: Path, system_id: str) -> Path:
    return instance / INSTANCE_DIR / "systems" / f"{system_id}.json"


def read_instance_config(instance: Path, system_id: str) -> dict | None:
    """Configuración de la instancia (versión de sus datos, idioma, opciones), o None si todavía no tiene."""
    path = instance_config_path(instance, system_id)
    return read_json(path) if path.exists() else None


def write_instance_config(instance: Path, system_id: str, config: dict) -> None:
    write_json(instance_config_path(instance, system_id), config)


@dataclass
class InstanceState:
    """Cómo está una instancia registrada frente a la versión disponible de su sistema."""
    system_id: str
    path: str
    description: str
    exists: bool
    config: dict | None
    available_version: str
    pending: list[Migration]

    @property
    def version(self) -> str | None:
        return self.config.get("version") if self.config else None

    @property
    def up_to_date(self) -> bool:
        return self.version == self.available_version

    def to_dict(self) -> dict:
        return {
            "system": self.system_id, "path": self.path, "description": self.description, "exists": self.exists,
            "version": self.version, "available_version": self.available_version, "up_to_date": self.up_to_date,
            "language": (self.config or {}).get("language"), "options": (self.config or {}).get("options", {}),
            "pending_migrations": [
                {"version": migration.version, "doc": str(migration.doc), "manual": migration.script is None}
                for migration in self.pending
            ],
        }


def instance_state(manifest: Manifest, registered: RegisteredInstance) -> InstanceState:
    path = registered.resolved()
    exists = path.is_dir()
    config = read_instance_config(path, manifest.id) if exists else None
    pending = manifest.pending_migrations(config["version"]) if config else []
    return InstanceState(manifest.id, registered.path, registered.description, exists, config, manifest.version, pending)


def instance_containing(path: Path) -> tuple[str, Path] | None:
    """Sistema e instancia registrada que contienen `path`, o None si no está dentro de ninguna. Lo usa el hook guard."""
    registry = Registry()
    for system_id in registry.installed_ids():
        for registered in registry.instances(system_id):
            if is_within(path, registered.resolved()):
                return system_id, registered.resolved()
    return None


@dataclass
class Instance:
    """Una instancia lista para los scripts de su sistema: su carpeta, su configuración y las etiquetas de su idioma."""
    system_id: str
    path: Path
    config: dict

    @property
    def language(self) -> str:
        return self.config.get("language", "en")

    @property
    def options(self) -> dict:
        return self.config.get("options", {})

    def label(self, group: str, key: str) -> str:
        """Texto de la instancia para un identificador canónico, por ejemplo label("fields", "priority") -> "prioridad"."""
        try:
            return self.config["labels"][group][key]
        except KeyError as error:
            raise SystemsError(f"the {self.system_id} instance has no label {group}.{key}") from error

    def save_config(self) -> None:
        write_instance_config(self.path, self.system_id, self.config)


def load_instance(system_id: str, path_arg: str | None = None) -> Instance:
    """La instancia de `path_arg` o, si no se da, la única registrada del sistema. Lanza si no hay o si hay varias."""
    if path_arg:
        path = resolve(path_arg)
    else:
        instances = Registry().instances(system_id)
        if not instances:
            raise SystemsError(f"{system_id} is not installed on this machine")
        if len(instances) > 1:
            raise SystemsError(f"{system_id} has several instances: pass --path")
        path = instances[0].resolved()
    config = read_instance_config(path, system_id)
    if config is None:
        raise SystemsError(f"{to_stored_path(path)} has no {system_id} config")
    return Instance(system_id, path, config)


def find_instance(system_id: str) -> Instance | None:
    """La instancia de otro sistema para integrarse con él, o None si no está instalado en este equipo."""
    instances = Registry().instances(system_id)
    return load_instance(system_id, str(instances[0].resolved())) if instances else None


def template_vars(labels: dict, options: dict) -> dict[str, str]:
    """
    Variables para las plantillas de un sistema: cada etiqueta de texto como `<grupo en singular>_<clave>`
    (`field_priority`, `folder_tasks`, `heading_analysis`…) y cada opción de texto como `option_<clave>`.
    """
    variables = {
        f"{group.removesuffix('s')}_{key}": value
        for group, values in labels.items() if isinstance(values, dict)
        for key, value in values.items() if isinstance(value, str)
    }
    variables.update({f"option_{key}": value for key, value in options.items() if isinstance(value, str)})
    return variables


# --- Reglas de la instancia (.claude/CLAUDE.md) --------------------------------------

def section_markers(system_id: str) -> tuple[str, str]:
    return f"<!-- system:{system_id}:start -->", f"<!-- system:{system_id}:end -->"


def upsert_section(text: str, system_id: str, body: str) -> str:
    """
    Pone `body` entre los marcadores del sistema, sustituyendo lo que hubiera entre ellos, o lo añade al final.
    El resto del archivo no cambia, así varios sistemas comparten el mismo CLAUDE.md y el usuario puede añadir lo suyo.
    """
    start, end = section_markers(system_id)
    block = f"{start}\n{body.strip()}\n{end}"
    if start in text and end in text:
        before, rest = text.split(start, 1)
        after = rest.split(end, 1)[1]
        return before + block + after
    separator = "\n\n" if text.strip() else ""
    return text.rstrip() + separator + block + "\n"


# --- Plugins activos ------------------------------------------------------------------

def plugin_link(system_id: str) -> Path:
    """Symlink que activa el plugin: Copilot CLI carga cada subcarpeta de systems-enabled/ con --plugin-dir."""
    return ENABLED_DIR / system_id


def plugin_enabled(manifest: Manifest) -> bool:
    link = plugin_link(manifest.id)
    return link.is_symlink() and link.resolve() == manifest.root.resolve()


# --- Obsidian ---------------------------------------------------------------------------

def obsidian_installed() -> bool:
    return shutil.which("obsidian") is not None or any(path.exists() for path in OBSIDIAN_PATHS)


def vault_root(path: Path) -> Path | None:
    """Vault de Obsidian que contiene `path` (la primera carpeta con .obsidian subiendo), o None si no está en ninguno."""
    for candidate in (path, *path.parents):
        if (candidate / ".obsidian").is_dir():
            return candidate
    return None


def enabled_vault_plugins(vault: Path) -> list[str]:
    """Plugins de comunidad activados en un vault (.obsidian/community-plugins.json)."""
    path = vault / ".obsidian" / "community-plugins.json"
    return json.loads(path.read_text()) if path.exists() else []


def required_plugins(manifest: Manifest, config: dict | None) -> list[str]:
    """Plugins de Obsidian que necesita una instancia: los del manifiesto y obsidian-git si el historial lo usa."""
    plugins = list(manifest.requires.get("obsidian_plugins", {}).get("required", []))
    if (config or {}).get("options", {}).get("history") == "obsidian-git":
        plugins.append("obsidian-git")
    return plugins
