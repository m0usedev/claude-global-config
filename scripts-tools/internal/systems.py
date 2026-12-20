#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Instala, actualiza y desinstala en este equipo los sistemas de ~/.copilot/systems. Solo lo usan Copilot y los hooks.

El usuario gestiona los sistemas pidiéndoselo a Copilot (skill install-update-systems) y ve su estado con
check_copilot_config. Nunca borra ni sobrescribe archivos del usuario dentro de una instancia.

Uso:
  systems.py list [--json]                    sistemas disponibles, instalados y versión de cada instancia
  systems.py status [<sistema>] [--json]      requisitos, opciones de instalación, plugin activo y
                                              migraciones pendientes de cada instancia
  systems.py install <sistema> --path RUTA (--new | --adopt) [--description TEXTO] [--option CLAVE=VALOR]... [--dry-run]
                                              crea (--new) o adopta (--adopt) una carpeta como instancia, la registra,
                                              le da permisos en settings.machine.json y activa el plugin
  systems.py uninstall <sistema> [--path RUTA] [--dry-run]
                                              quita la instancia del registro y sus permisos; no borra nada de ella
  systems.py enable <sistema>                 vuelve a activar el plugin de un sistema instalado
  systems.py configure <sistema> [--path RUTA] --option CLAVE=VALOR... [--dry-run]
                                              cambia opciones de una instancia ya instalada (no el idioma) y
                                              vuelve a generar lo que depende de ellas
  systems.py migrate <sistema> [--path RUTA] [--dry-run]
                                              aplica las migraciones pendientes que traen migrate.py y se para en las manuales
  systems.py mark-migrated <sistema> --path RUTA --version X.Y.Z
                                              registra una migración manual hecha siguiendo su MIGRATION.md
  systems.py snapshot <sistema> [--path RUTA] -m MENSAJE
                                              guarda los cambios de la instancia en su git (solo en local, sin push);
                                              solo si su historial es claude-commits
  systems.py context <sistema>                hook UserPromptSubmit del plugin: resumen del sistema para Copilot
                                              (solo en el primer mensaje de cada sesión)

Tipos de opción (--option): choice (uno de sus valores), list (valores separados por comas),
text (tal cual) y workflow (un flujo predefinido del idioma, o @ruta.json con uno a medida).

Se llama por su ruta: python3 ~/.copilot/scripts-tools/internal/systems.py <subcomando>
Solo usa la librería estándar, así que el hook funciona aunque todavía no exista el venv.
"""

# Los módulos compartidos (_style, _systems...) viven en tools/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tools"))

import argparse
import json
import shlex
import string
import subprocess
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable

import _hooks
import _style as style
import _systems
from _dates import machine_timezone, valid_timezone
from _paths import is_within, resolve, to_stored_path
from _systems import Manifest, RegisteredInstance, Registry, SystemsError

HISTORY_WITH_GIT = {"claude-commits", "obsidian-git"}
# Opciones que deben coincidir en todos los sistemas instalados en la misma carpeta (comparten git y notas)
SHARED_OPTIONS = ("history", "timezone")
CLAUDE_COMMITS = "claude-commits"
PERMISSION_LEVELS = ("allow", "ask", "deny")
INSTALL_MODES = ("new", "adopt")


@dataclass
class Action:
    """Un paso de una instalación o desinstalación: lo que se enseña con --dry-run y lo que se ejecuta."""
    description: str
    run: Callable[[], None]


def nothing() -> None:
    """Acción que solo informa: el paso ya está hecho."""


def run_actions(actions: list[Action], dry_run: bool) -> None:
    """Enseña los pasos (--dry-run) o los ejecuta en orden. Si uno falla, lanza y los siguientes no se ejecutan."""
    print(style.section("Planned changes (dry run: nothing was changed)" if dry_run else "Changes"))
    for action in actions:
        if not dry_run:
            action.run()
        print(style.hanging(f"  {style.symbol('info' if dry_run else 'ok')} ", action.description))


# --- Git -------------------------------------------------------------------------------

def run_git(path: Path, *args: str) -> str:
    """Salida de un comando git en `path`. Lanza SystemsError si falla."""
    result = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise SystemsError(f"git {args[0]} failed in {to_stored_path(path)}: {result.stderr.strip()}")
    return result.stdout.strip()


def git_toplevel(path: Path) -> Path | None:
    """Raíz del repo git que contiene `path` (o su carpeta existente más cercana), o None si no está en ninguno."""
    existing = next(candidate for candidate in (path, *path.parents) if candidate.exists())
    result = subprocess.run(["git", "-C", str(existing), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return resolve(result.stdout.strip()) if result.returncode == 0 else None


def commit_all(path: Path, message: str) -> str:
    """Guarda en un commit todos los cambios del repo de la instancia. Devuelve el hash corto, o "" si no había cambios."""
    if not run_git(path, "status", "--porcelain"):
        return ""
    run_git(path, "add", "-A")
    run_git(path, "commit", "--quiet", "-m", message)
    return run_git(path, "rev-parse", "--short", "HEAD")


# --- Opciones e instancias -------------------------------------------------------------

def parse_option_pairs(pairs: list[str]) -> dict[str, str]:
    """Los `--option clave=valor` como diccionario."""
    options = {}
    for pair in pairs:
        key, separator, value = pair.partition("=")
        if not separator or not key:
            raise SystemsError(f"'{pair}' is not in key=value format")
        options[key.strip()] = value.strip()
    return options


def locale_for(manifest: Manifest, language: str) -> dict:
    """Textos del sistema en ese idioma, o vacío si el sistema no tiene locales."""
    return manifest.locale(language) if manifest.locales() else {}


def validate_workflow(workflow: dict) -> dict:
    """
    Comprueba que un flujo de estados es coherente: estados únicos, estado inicial y finales entre ellos, y transiciones
    entre estados que existen. `mode: free` permite cualquier cambio; `flow` solo los de `transitions`.
    """
    states = workflow.get("states")
    if not isinstance(states, list) or not states or len(set(states)) != len(states) or not all(
            isinstance(state, str) and state.strip() for state in states):
        raise SystemsError("a workflow needs a list of unique, non-empty states")
    mode = workflow.get("mode", "flow")
    if mode not in ("free", "flow"):
        raise SystemsError(f"workflow mode must be free or flow, not '{mode}'")
    initial = workflow.get("initial", states[0])
    final = workflow.get("final", [])
    transitions = workflow.get("transitions", {}) if mode == "flow" else {}
    unknown = {initial, *final, *transitions, *(target for targets in transitions.values() for target in targets)} - set(states)
    if unknown:
        raise SystemsError(f"the workflow uses states that aren't in its list: {', '.join(sorted(unknown))}")
    result = {"mode": mode, "states": states, "initial": initial, "final": final, "transitions": transitions}
    return {**result, "preset": workflow.get("preset", "custom")}


def load_workflow(raw: str, locale: dict) -> dict:
    """Un flujo predefinido del locale por su nombre, o uno a medida desde `@ruta.json`."""
    if raw.startswith("@"):
        path = resolve(raw[1:])
        if not path.is_file():
            raise SystemsError(f"workflow file not found: {path}")
        return validate_workflow({**_systems.read_json(path), "preset": "custom"})
    presets = locale.get("workflows", {})
    if raw not in presets:
        raise SystemsError(f"'{raw}' is not a workflow. Presets: {', '.join(presets) or 'none'}, or @file.json")
    return validate_workflow({**presets[raw], "preset": raw})


def option_default(spec: dict, locale: dict) -> object:
    """
    Valor por defecto de una opción. `locale:<clave>` se toma de `defaults` del locale del idioma elegido, y
    `machine` en una opción `timezone`, de la zona horaria de este equipo.
    """
    default = spec.get("default")
    if spec.get("type") == "timezone" and default == "machine":
        return machine_timezone()
    if isinstance(default, str) and default.startswith("locale:"):
        key = default.removeprefix("locale:")
        if key not in locale.get("defaults", {}):
            raise SystemsError(f"the locale has no default '{key}'")
        return locale["defaults"][key]
    return default


def parse_option(manifest: Manifest, key: str, spec: dict, raw: str, locale: dict) -> object:
    """
    Valor de una opción a partir del texto de `--option`, según su tipo:
    `choice` (uno de sus valores), `list` (separados por comas; vacía solo con allow_empty),
    `workflow` (preset o @archivo.json), `timezone` (una zona IANA como Europe/Madrid) y `text` (tal cual).
    """
    kind = spec.get("type", "text")
    if kind == "timezone":
        if not valid_timezone(raw):
            raise SystemsError(f"'{raw}' is not a time zone this machine knows: use an IANA name like Europe/Madrid")
        return raw
    if kind == "choice":
        choices = manifest.locales() if spec.get("from") == "locales" else spec.get("options", [])
        if raw not in choices:
            raise SystemsError(f"'{raw}' is not valid for {key}. Options: {', '.join(choices)}")
        return raw
    if kind == "list":
        values = [item.strip() for item in raw.split(",") if item.strip()]
        if not values and not spec.get("allow_empty"):
            raise SystemsError(f"{key} needs at least one value")
        return values
    if kind == "workflow":
        return load_workflow(raw, locale)
    if kind == "map":
        return parse_map(key, raw)
    return raw


def parse_map(key: str, raw: str) -> dict:
    """Valor de una opción `map`: pares `clave:valor` separados por comas (`proyectos:Proyectos,clientes:Clientes`)."""
    result = {}
    for pair in (item.strip() for item in raw.split(",") if item.strip()):
        name, separator, value = pair.partition(":")
        if not separator or not name.strip() or not value.strip():
            raise SystemsError(f"'{pair}' is not valid for {key}: use key:value pairs separated by commas")
        result[name.strip()] = value.strip()
    return result


def resolve_options(manifest: Manifest, given: dict[str, str], mode: str) -> dict:
    """
    Valor de cada opción del manifiesto: el dado o su valor por defecto. Primero se resuelve el idioma, porque
    los valores por defecto `locale:` y los flujos predefinidos dependen de él. Las opciones de otro modo de
    instalación no se usan.
    """
    unknown = set(given) - set(manifest.options)
    if unknown:
        raise SystemsError(f"unknown options for {manifest.id}: {', '.join(sorted(unknown))}")
    language_spec = manifest.options.get("language", {})
    language = given.get("language", language_spec.get("default", "en"))
    locale = locale_for(manifest, language)
    resolved = {}
    for key, spec in manifest.options.items():
        only_for = spec.get("only_for")
        if only_for and only_for != mode:
            if key in given:
                raise SystemsError(f"option '{key}' only applies to --{only_for}")
            continue
        if key in given:
            resolved[key] = parse_option(manifest, key, spec, given[key], locale)
            continue
        default = option_default(spec, locale)
        resolved[key] = load_workflow(default, locale) if spec.get("type") == "workflow" and isinstance(default, str) else default
    return resolved


def describe_value(value: object) -> str:
    """Una opción en pocas palabras: las listas separadas por comas y los flujos por su nombre y sus estados."""
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) or "(free)"
    if isinstance(value, dict) and "states" in value:
        return f"{value.get('preset', 'custom')} ({', '.join(value['states'])})"
    if isinstance(value, dict):
        return ", ".join(f"{key}:{item}" for key, item in value.items()) or "(none)"
    return str(value)


def select_instances(manifest: Manifest, registry: Registry, path_arg: str | None) -> list[RegisteredInstance]:
    """La instancia de `--path` o, sin él, todas las del sistema. Lanza si no hay ninguna."""
    if path_arg:
        found = registry.find(manifest.id, resolve(path_arg))
        if found is None:
            raise SystemsError(f"{manifest.id} has no instance at {to_stored_path(path_arg)}")
        return [found]
    instances = registry.instances(manifest.id)
    if not instances:
        raise SystemsError(f"{manifest.id} is not installed on this machine")
    return instances


def select_one(manifest: Manifest, registry: Registry, path_arg: str | None) -> RegisteredInstance:
    """Una sola instancia: la de `--path`, o la única que hay. Lanza si hay varias y no se ha dicho cuál."""
    instances = select_instances(manifest, registry, path_arg)
    if len(instances) > 1:
        paths = ", ".join(instance.path for instance in instances)
        raise SystemsError(f"{manifest.id} has several instances: pass --path ({paths})")
    return instances[0]


def require_config(path: Path, system_id: str) -> dict:
    config = _systems.read_instance_config(path, system_id)
    if config is None:
        raise SystemsError(f"{to_stored_path(path)} has no {system_id} config ({_systems.instance_config_path(path, system_id)})")
    return config


def set_instance_version(path: Path, system_id: str, version: str) -> None:
    config = require_config(path, system_id)
    config["version"] = version
    _systems.write_instance_config(path, system_id, config)


def missing_plugins(manifest: Manifest, state: _systems.InstanceState) -> list[str]:
    """Plugins de Obsidian que necesita la instancia y no están activados en su vault."""
    required = _systems.required_plugins(manifest, state.config)
    vault = _systems.vault_root(resolve(state.path)) if state.exists else None
    enabled = _systems.enabled_vault_plugins(vault) if vault else []
    return [plugin for plugin in required if plugin not in enabled]


# --- Permisos ------------------------------------------------------------------------------

def edit_targets(path: Path, permissions: dict, variables: dict) -> list[Path]:
    """
    Carpetas a las que se aplica el permiso de edición: las de `edit_paths` (con las etiquetas de la instancia, por
    ejemplo `$folder_docs`) o, si el sistema no las tiene, toda la instancia. Así varios sistemas pueden compartir un
    vault con permisos de edición distintos en sus carpetas.
    """
    paths = permissions.get("edit_paths") or []
    return [path / string.Template(item).safe_substitute(variables) for item in paths] or [path]


def instance_variables(path: Path, system_id: str) -> dict:
    """Variables de las plantillas de una instancia instalada, sacadas de su configuración (etiquetas y opciones)."""
    config = _systems.read_instance_config(path, system_id) or {}
    return _systems.template_vars(config.get("labels", {}), config.get("options", {}))


def permission_entries(path: Path, permissions: dict, variables: dict | None = None) -> list:
    """
    Entradas de settings.machine.json para una instancia, cada una con si la comparte con otras instancias de la
    misma carpeta (la de lectura y la de edición de toda la carpeta) o es solo suya (la de cada `edit_paths`).
    Leer con `allow` la añade a additionalDirectories (Copilot la lee sin preguntar); el resto de niveles son reglas
    Read(...) y Edit(...) en allow, ask o deny.
    """
    from manage_permission_directories_copilot import (
        ADDITIONAL, MACHINE_SETTINGS, DirectoryEntry, to_additional_directory, to_rule_pattern,
    )

    read, edit = permissions.get("read", "allow"), permissions.get("edit", "ask")
    invalid = [level for level in (read, edit) if level not in PERMISSION_LEVELS]
    if invalid:
        raise SystemsError(f"invalid permission level: {', '.join(invalid)} (use {', '.join(PERMISSION_LEVELS)})")
    pattern = to_rule_pattern(str(path))
    read_entry = (DirectoryEntry(ADDITIONAL, to_additional_directory(str(path)), (), MACHINE_SETTINGS) if read == "allow"
                  else DirectoryEntry(read, pattern, ("Read",), MACHINE_SETTINGS))
    entries = [(read_entry, True)]
    for target in edit_targets(path, permissions, variables or {}):
        entries.append((DirectoryEntry(edit, to_rule_pattern(str(target)), ("Edit",), MACHINE_SETTINGS), target == path))
    return entries


def update_permissions(path: Path, permissions: dict, add: bool, variables: dict | None = None,
                       keep_shared: bool = False) -> None:
    """
    Añade o quita los permisos de una instancia en settings.machine.json (con copia previa en ~/.copilot/backups).
    Con `keep_shared`, al quitar se conservan las entradas de toda la carpeta, que otra instancia sigue usando.
    """
    from manage_permission_directories_copilot import MACHINE_SETTINGS, SettingsFile

    machine = SettingsFile(_systems.COPILOT_DIR / MACHINE_SETTINGS)
    for entry, shared in permission_entries(path, permissions, variables):
        if add:
            machine.add(entry)
        elif not (shared and keep_shared):
            machine.remove(entry)
    machine.save(_systems.COPILOT_DIR / "backups")


def describe_permissions(permissions: dict, variables: dict | None = None) -> str:
    paths = [string.Template(item).safe_substitute(variables or {}) for item in permissions.get("edit_paths") or []]
    where = f" in {', '.join(paths)}" if paths else ""
    return f"read {permissions.get('read', 'allow')}, edit {permissions.get('edit', 'ask')}{where}"


# --- Plugin -----------------------------------------------------------------------------------

def link_plugin(manifest: Manifest) -> None:
    """Crea el symlink que activa el plugin. Si ya hay otro symlink con ese nombre, lo sustituye."""
    link = _systems.plugin_link(manifest.id)
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        raise SystemsError(f"{link} exists and is not a symlink: remove it and run enable again")
    link.symlink_to(manifest.root.resolve())


def unlink_plugin(manifest: Manifest) -> None:
    link = _systems.plugin_link(manifest.id)
    if link.is_symlink():
        link.unlink()


# --- install -------------------------------------------------------------------------------------

def validate_install_target(manifest: Manifest, registry: Registry, path: Path, mode: str) -> None:
    """Comprueba que la carpeta puede ser una instancia nueva del sistema con ese modo de instalación."""
    modes = manifest.instance.get("modes", list(INSTALL_MODES))
    if mode not in modes:
        raise SystemsError(f"{manifest.id} can't be installed with --{mode} (allowed: {', '.join(modes)})")
    if is_within(path, resolve(_systems.COPILOT_DIR)):
        raise SystemsError("an instance can't live inside ~/.copilot: the notes are data, not configuration")
    if registry.find(manifest.id, path):
        raise SystemsError(f"{manifest.id} is already installed at {to_stored_path(path)}")
    existing = registry.instances(manifest.id)
    if existing and not manifest.instance.get("multiple"):
        raise SystemsError(f"{manifest.id} allows one instance and already has {existing[0].path}")
    if mode == "new" and path.exists() and any(path.iterdir()):
        raise SystemsError(f"{to_stored_path(path)} already has content: use --adopt to use it as it is")
    if mode == "adopt" and not path.is_dir():
        raise SystemsError(f"{to_stored_path(path)} is not an existing folder: use --new to create it")


def structure_actions(manifest: Manifest, path: Path, structure: str | None, language: str) -> list[Action]:
    """Carpetas de la estructura elegida, con los nombres del idioma de la instancia (locales/<idioma>.json)."""
    if not structure or structure == "empty":
        return []
    folders = manifest.locale(language).get("structure", {}).get(structure, [])
    return [Action(f"create folder {folder}/", lambda folder=folder: (path / folder).mkdir(parents=True, exist_ok=True))
            for folder in folders]


def describe_options(options: dict) -> str:
    return "; ".join(f"{key}={describe_value(value)}" for key, value in options.items())


def config_action(manifest: Manifest, path: Path, language: str, options: dict, labels: dict,
                  existing: dict | None) -> Action:
    """
    Escribe la configuración de la instancia, o conserva la que ya tiene (por ejemplo, un vault sincronizado).
    Guarda también las etiquetas del idioma, para que un cambio en el locale del repo no altere lo ya instalado.
    """
    if existing:
        return Action(f"keep the existing instance config (v{existing.get('version')}, language {language}, "
                      f"{describe_options(existing.get('options', {}))}): the options given now are not applied", nothing)
    config = {"system": manifest.id, "version": manifest.version, "language": language, "options": options,
              "installed": date.today().isoformat()}
    if labels:
        config["labels"] = labels
    config_path = _systems.instance_config_path(path, manifest.id).relative_to(path)
    return Action(f"write {config_path} (v{manifest.version}, language {language}, {describe_options(options)})",
                  lambda: _systems.write_instance_config(path, manifest.id, config))


def scaffold_actions(manifest: Manifest, path: Path, variables: dict) -> list[Action]:
    """
    Carpetas y archivos de `scaffold` del manifiesto, con las variables de las etiquetas en sus rutas y contenidos.
    Lo que ya existe se conserva. Los archivos con `"when": "new_vault"` (la configuración de Obsidian) solo se
    crean si la instancia no está ya dentro de un vault.
    """
    actions = []
    for folder in manifest.scaffold.get("folders", []):
        target = path / string.Template(folder).safe_substitute(variables)
        if not target.is_dir():
            actions.append(Action(f"create folder {target.relative_to(path)}/",
                                  lambda target=target: target.mkdir(parents=True, exist_ok=True)))
    in_vault = _systems.vault_root(path) is not None
    for spec in manifest.scaffold.get("files", []):
        if spec.get("when") == "new_vault" and in_vault:
            continue
        target = path / string.Template(spec["to"]).safe_substitute(variables)
        relative = target.relative_to(path)
        if target.exists():
            actions.append(Action(f"keep the existing {relative}", nothing))
            continue
        content = string.Template(manifest.template(spec["template"])).safe_substitute(variables)

        def write(target: Path = target, content: str = content) -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)

        actions.append(Action(f"create {relative}", write))
    return actions


def system_command(manifest: Manifest, command: str, path: Path, extra: tuple[str, ...] = ()) -> list[str]:
    """Línea de comandos de un script del sistema (`scripts/x.py subcomando {path}`), con la ruta de la instancia."""
    parts = shlex.split(command)
    script = manifest.root / parts[0]
    if not script.is_file():
        raise SystemsError(f"{manifest.id} has no script {parts[0]}")
    return [sys.executable, str(script), *(part.replace("{path}", str(path)) for part in parts[1:]), *extra]


def run_system_command(manifest: Manifest, command: str, path: Path) -> None:
    """Ejecuta un comando del sistema. Lo que imprime (por ejemplo, avisos sobre las notas) se enseña sangrado."""
    result = subprocess.run(system_command(manifest, command, path), capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise SystemsError(f"'{command}' failed: {(result.stderr or result.stdout).strip()}")
    for line in result.stdout.strip().splitlines():
        print(style.hanging("      ", style.muted(line)))


def post_install_actions(manifest: Manifest, path: Path) -> list[Action]:
    """Los comandos `post_install` del sistema: generan lo que depende de las opciones (por ejemplo, el diagrama de estados)."""
    return [Action(f"run {command.replace('{path}', '<instance>')}",
                   lambda command=command: run_system_command(manifest, command, path))
            for command in manifest.post_install]


def rules_action(manifest: Manifest, path: Path, variables: dict) -> Action:
    """Añade la sección del sistema a .claude/CLAUDE.md de la instancia. Si ya la tiene, no la toca."""
    rules = path / _systems.INSTANCE_RULES_FILE
    current = rules.read_text() if rules.exists() else ""
    if _systems.section_markers(manifest.id)[0] in current:
        return Action(f"keep the existing {manifest.id} section of {_systems.INSTANCE_RULES_FILE}", nothing)
    body = string.Template(manifest.template("CLAUDE.md")).safe_substitute(variables)

    def write() -> None:
        rules.parent.mkdir(parents=True, exist_ok=True)
        rules.write_text(_systems.upsert_section(rules.read_text() if rules.exists() else "", manifest.id, body))

    verb = "add the" if rules.exists() else "create"
    return Action(f"{verb} {manifest.id} section in {_systems.INSTANCE_RULES_FILE}", write)


def git_actions(manifest: Manifest, path: Path, history: str) -> list[Action]:
    """
    Repo propio de la instancia para el historial de las notas. Si la carpeta está dentro de otro repo (por ejemplo
    un home versionado), se crea uno propio igualmente: los commits de la instancia nunca van a un repo ajeno.
    """
    actions = []
    if git_toplevel(path) != path:
        actions.append(Action("initialize a git repo in the instance (local history of the notes, never pushed)",
                              lambda: run_git(path, "init", "--quiet")))
    missing_attributes = _systems.missing_gitattributes(path)
    if missing_attributes:
        actions.append(Action(f"add to .gitattributes: {', '.join(missing_attributes)}",
                              lambda: _systems.add_gitattributes(path)))
    gitignore = path / ".gitignore"
    present = set(gitignore.read_text().splitlines()) if gitignore.exists() else set()
    missing = [line for line in manifest.template("gitignore").splitlines() if line.strip() and line not in present]
    if missing:
        def append() -> None:
            current = gitignore.read_text() if gitignore.exists() else ""
            separator = "" if not current or current.endswith("\n") else "\n"
            gitignore.write_text(current + separator + "\n".join(missing) + "\n")
        actions.append(Action(f"add to .gitignore: {', '.join(missing)}", append))
    if history == CLAUDE_COMMITS:
        actions.append(Action("commit the current content as the starting point of the history",
                              lambda: commit_all(path, f"{manifest.name}: start of the history")))
    return actions


def plan_install(manifest: Manifest, registry: Registry, path: Path, mode: str, description: str,
                 options: dict) -> list[Action]:
    """
    Lista ordenada de pasos de una instalación. No cambia nada: run_actions los ejecuta o solo los enseña.
    Si la carpeta ya tiene configuración de este sistema (un vault sincronizado desde otro equipo), mandan
    su idioma y sus opciones, no las dadas ahora.
    """
    existing = _systems.read_instance_config(path, manifest.id) if path.exists() else None
    settings = dict(existing.get("options", {})) if existing else dict(options)
    language = existing.get("language", "en") if existing else settings.pop("language", "en")
    labels = existing.get("labels", {}) if existing else locale_for(manifest, language).get("labels", {})
    variables = {**_systems.template_vars(labels, settings), "name": manifest.name, "system": manifest.id,
                 "language": language, "description": description or manifest.name}
    actions = []
    if mode == "new":
        actions.append(Action(f"create folder {to_stored_path(path)}", lambda: path.mkdir(parents=True, exist_ok=True)))
    actions += structure_actions(manifest, path, settings.get("structure"), language)
    actions += scaffold_actions(manifest, path, variables)
    actions.append(config_action(manifest, path, language, settings, labels, existing))
    actions.append(rules_action(manifest, path, variables))
    actions += post_install_actions(manifest, path)
    if settings.get("history") in HISTORY_WITH_GIT:
        actions += git_actions(manifest, path, settings["history"])

    def register() -> None:
        registry.add(manifest.id, path, description)
        registry.save()

    actions.append(Action(f"register the instance in {to_stored_path(registry.path)}", register))
    actions.append(Action(f"settings.machine.json: {describe_permissions(manifest.permissions, variables)} for {to_stored_path(path)}",
                          lambda: update_permissions(path, manifest.permissions, add=True, variables=variables)))
    if _systems.plugin_enabled(manifest):
        actions.append(Action("plugin already enabled", nothing))
    else:
        actions.append(Action(f"enable the plugin: {to_stored_path(_systems.plugin_link(manifest.id))}",
                              lambda: link_plugin(manifest)))
    return actions


def install(manifest: Manifest, path_arg: str, mode: str, description: str, option_pairs: list[str], dry_run: bool) -> None:
    """Orquesta la instalación: valida, prepara los pasos y los ejecuta (o los enseña con --dry-run)."""
    registry = Registry()
    path = resolve(path_arg)
    validate_install_target(manifest, registry, path, mode)
    options = resolve_options(manifest, parse_option_pairs(option_pairs), mode)
    check_shared_options(manifest, registry, path, options)
    print(style.title(f"Install {manifest.name} at {to_stored_path(path)}"))
    run_actions(plan_install(manifest, registry, path, mode, description, options), dry_run)
    if not dry_run:
        print(style.hint("the plugin loads in the next Copilot session (copilot_setup or the copilot alias)"))


def shared_option_actions(manifest: Manifest, path: Path, changed: dict) -> list[Action]:
    """Al cambiar una opción compartida (SHARED_OPTIONS), el mismo cambio en los demás sistemas de la carpeta."""
    actions = []
    registry = Registry()
    for system_id in registry.installed_ids():
        if system_id == manifest.id or not registry.find(system_id, path):
            continue
        other = _systems.read_instance_config(path, system_id) or {}
        updates = {key: value for key, value in changed.items()
                   if key in other.get("options", {}) and other["options"][key] != value}
        if updates:
            def save_other(system_id: str = system_id, other: dict = other, updates: dict = updates) -> None:
                other["options"].update(updates)
                _systems.write_instance_config(path, system_id, other)
            described = ", ".join(f"{key} → {describe_value(value)}" for key, value in updates.items())
            actions.append(Action(f"{system_id} shares the folder: {described}", save_other))
    return actions


def check_shared_options(manifest: Manifest, registry: Registry, path: Path, options: dict) -> None:
    """
    Los sistemas que comparten una carpeta comparten su git y sus notas, así que tienen que llevar el historial de la
    misma forma y escribir las horas en la misma zona (SHARED_OPTIONS). Si la carpeta ya tiene la configuración de
    este sistema (un vault sincronizado), manda la suya.
    """
    existing = (_systems.read_instance_config(path, manifest.id) or {}).get("options", {}) if path.exists() else {}
    for key in SHARED_OPTIONS:
        value = existing.get(key) or options.get(key)
        if not value or key not in manifest.options:
            continue
        for system_id in registry.installed_ids():
            if system_id == manifest.id or not registry.find(system_id, path):
                continue
            other = (_systems.read_instance_config(path, system_id) or {}).get("options", {}).get(key)
            if other and other != value:
                raise SystemsError(f"{system_id} shares {to_stored_path(path)} with {key} '{other}': install {manifest.id} "
                                   f"with --option {key}={other}, so both keep the same {key}")


# --- uninstall y enable -------------------------------------------------------------------------

def directory_still_used(path: Path, registry: Registry) -> bool:
    """Otra instancia (de cualquier sistema) en la misma carpeta sigue necesitando sus permisos."""
    return any(registry.find(system_id, path) for system_id in registry.installed_ids())


def uninstall(manifest: Manifest, path_arg: str | None, dry_run: bool) -> None:
    """Orquesta la desinstalación: quita las instancias del registro y sus permisos, y el plugin si no queda ninguna."""
    registry = Registry()
    targets = select_instances(manifest, registry, path_arg)
    print(style.title(f"Uninstall {manifest.name}"))
    actions = []
    for registered in targets:
        path = registered.resolved()

        def unregister(path: Path = path) -> None:
            registry.remove(manifest.id, path)
            registry.save()

        def remove_permissions(path: Path = path) -> None:
            update_permissions(path, manifest.permissions, add=False, variables=instance_variables(path, manifest.id),
                               keep_shared=directory_still_used(path, registry))

        actions.append(Action(f"unregister {registered.path}", unregister))
        actions.append(Action(f"remove its permissions from settings.machine.json ({describe_permissions(manifest.permissions)})",
                              remove_permissions))
    if len(targets) == len(registry.instances(manifest.id)):
        actions.append(Action("disable the plugin (no instances left)", lambda: unlink_plugin(manifest)))
    run_actions(actions, dry_run)
    print(style.hint("nothing inside the instance was deleted: notes, config and its git history stay as they are"))


def enable(manifest: Manifest) -> None:
    if not Registry().instances(manifest.id):
        raise SystemsError(f"{manifest.id} is not installed: install it first")
    link_plugin(manifest)
    print(style.success(f"{manifest.id} plugin enabled") + style.muted("  (loads in the next Copilot session)"))


# --- configure ------------------------------------------------------------------------------------

def configure(manifest: Manifest, path_arg: str | None, option_pairs: list[str], dry_run: bool) -> None:
    """
    Orquesta el cambio de opciones de una instancia ya instalada: las valida como al instalar, las guarda y vuelve
    a ejecutar post_install (por ejemplo, para regenerar el diagrama de estados). El idioma no se cambia aquí:
    cambiarlo exige una migración de las notas.
    """
    path = select_one(manifest, Registry(), path_arg).resolved()
    config = require_config(path, manifest.id)
    given = parse_option_pairs(option_pairs)
    if not given:
        raise SystemsError("nothing to change: pass --option key=value")
    if "language" in given:
        raise SystemsError("the language can't change with configure: the notes would need a migration")
    unknown = set(given) - set(manifest.options)
    if unknown:
        raise SystemsError(f"unknown options for {manifest.id}: {', '.join(sorted(unknown))}")

    # Validar todas las opciones antes de cambiar nada
    locale = locale_for(manifest, config.get("language", "en"))
    options = dict(config.get("options", {}))
    actions = []
    for key, raw in given.items():
        spec = manifest.options[key]
        if spec.get("only_for"):
            raise SystemsError(f"option '{key}' only applies when installing")
        value = parse_option(manifest, key, spec, raw, locale)
        actions.append(Action(f"{key}: {describe_value(options.get(key))} → {describe_value(value)}", nothing))
        options[key] = value

    def save() -> None:
        config["options"] = options
        _systems.write_instance_config(path, manifest.id, config)

    actions.append(Action(f"save {_systems.instance_config_path(path, manifest.id).relative_to(path)}", save))
    actions += shared_option_actions(manifest, path, {key: options[key] for key in given if key in SHARED_OPTIONS})
    if "history" in given and options["history"] in HISTORY_WITH_GIT:
        actions += git_actions(manifest, path, options["history"])
    actions += post_install_actions(manifest, path)
    print(style.title(f"Configure {manifest.name} at {to_stored_path(path)}"))
    run_actions(actions, dry_run)


# --- migrate y mark-migrated ----------------------------------------------------------------------

def run_migration_script(migration: _systems.Migration, path: Path, dry_run: bool) -> None:
    """Ejecuta migrate.py con la ruta de la instancia. Su salida se ve tal cual; si falla, lanza."""
    command = [sys.executable, str(migration.script), str(path)] + (["--dry-run"] if dry_run else [])
    sys.stdout.flush()  # que lo impreso antes salga antes que la salida del script
    result = subprocess.run(command)
    if result.returncode != 0:
        raise SystemsError(f"migration {migration.version} failed (exit code {result.returncode}); the version was not changed")


def migrate_instance(manifest: Manifest, path: Path, dry_run: bool) -> None:
    """Aplica en orden las migraciones pendientes de una instancia. Se para en la primera manual."""
    version = require_config(path, manifest.id)["version"]
    if _systems.parse_version(version) > _systems.parse_version(manifest.version):
        raise SystemsError(f"{to_stored_path(path)} (v{version}) is newer than the system (v{manifest.version}): "
                           "update ~/.copilot first")
    if version == manifest.version:
        print(style.section(f"{to_stored_path(path)}: v{version}"))
        print(f"  {style.symbol('ok')} up to date")
        return
    print(style.section(f"{to_stored_path(path)}: v{version} → v{manifest.version}"))
    for migration in manifest.pending_migrations(version):
        if migration.script is None:
            print(style.hanging(f"  {style.symbol('warning')} ", f"{migration.version} is a manual migration: follow "
                                f"{migration.doc}, then run mark-migrated {manifest.id} --path {to_stored_path(path)} "
                                f"--version {migration.version}"))
            return
        run_migration_script(migration, path, dry_run)
        if not dry_run:
            set_instance_version(path, manifest.id, migration.version)
        print(f"  {style.symbol('info' if dry_run else 'ok')} {migration.version} {'checked (dry run)' if dry_run else 'applied'}")
    if not dry_run:
        set_instance_version(path, manifest.id, manifest.version)
    print(f"  {style.symbol('info' if dry_run else 'ok')} {'would be' if dry_run else 'now'} at v{manifest.version}")


def migrate(manifest: Manifest, path_arg: str | None, dry_run: bool) -> None:
    print(style.title(f"Migrate {manifest.name}" + (" (dry run)" if dry_run else "")))
    for registered in select_instances(manifest, Registry(), path_arg):
        migrate_instance(manifest, registered.resolved(), dry_run)


def mark_migrated(manifest: Manifest, path_arg: str, version: str) -> None:
    """Sube la versión de la instancia después de una migración manual. Solo hacia delante y hasta la disponible."""
    path = select_one(manifest, Registry(), path_arg).resolved()
    current = require_config(path, manifest.id)["version"]
    if not _systems.parse_version(current) < _systems.parse_version(version) <= _systems.parse_version(manifest.version):
        raise SystemsError(f"version must be newer than v{current} and not newer than v{manifest.version}")
    set_instance_version(path, manifest.id, version)
    print(style.success(f"{to_stored_path(path)} is now at v{version}"))


# --- snapshot -------------------------------------------------------------------------------------

def snapshot(manifest: Manifest, path_arg: str | None, message: str) -> None:
    """Commit local de los cambios de la instancia. Solo en instancias con historial claude-commits y repo propio."""
    path = select_one(manifest, Registry(), path_arg).resolved()
    history = require_config(path, manifest.id).get("options", {}).get("history")
    if history != CLAUDE_COMMITS:
        raise SystemsError(f"the history of {to_stored_path(path)} is '{history}': Copilot doesn't commit there")
    if git_toplevel(path) != path:
        raise SystemsError(f"{to_stored_path(path)} has no git repo of its own")
    commit = commit_all(path, message)
    print(style.success(f"saved {commit}: {message}") if commit else style.muted("nothing to save"))


# --- list, status y context ---------------------------------------------------------------------------

def system_report(manifest: Manifest, registry: Registry) -> dict:
    """Todo lo que hace falta para instalar o revisar un sistema: opciones, requisitos y estado de sus instancias."""
    instances = []
    for registered in registry.instances(manifest.id):
        state = _systems.instance_state(manifest, registered)
        instances.append({**state.to_dict(), "missing_plugins": missing_plugins(manifest, state)})
    return {
        "id": manifest.id, "name": manifest.name, "version": manifest.version, "description": manifest.description,
        "plugin_enabled": _systems.plugin_enabled(manifest),
        "obsidian": manifest.requires.get("obsidian", "none"), "obsidian_installed": _systems.obsidian_installed(),
        "optional_plugins": manifest.requires.get("obsidian_plugins", {}).get("optional", []),
        "integrates_with": manifest.integrates_with, "modes": manifest.instance.get("modes", list(INSTALL_MODES)),
        "multiple_instances": bool(manifest.instance.get("multiple")), "locales": manifest.locales(),
        "options": manifest.options, "permissions": manifest.permissions, "instances": instances,
        "language_defaults": language_defaults(manifest),
    }


def language_defaults(manifest: Manifest) -> dict:
    """Por idioma, los valores por defecto de las opciones `locale:` y los estados de cada flujo predefinido."""
    result = {}
    for language in manifest.locales():
        locale = manifest.locale(language)
        workflows = {name: workflow.get("states", []) for name, workflow in locale.get("workflows", {}).items()}
        result[language] = {"defaults": locale.get("defaults", {}), "workflows": workflows}
    return result


def instance_line(instance: dict) -> str:
    """Una instancia en una línea: ruta, descripción, versión e idioma, y si está al día."""
    if not instance["exists"]:
        return f"{instance['path']}  {style.paint('folder not found', 'red')}"
    if instance["version"] is None:
        return f"{instance['path']}  {style.paint('no instance config', 'red')}"
    state = style.paint("up to date", "green") if instance["up_to_date"] else style.paint(
        f"v{instance['available_version']} available, {len(instance['pending_migrations'])} migrations", "yellow")
    description = f" ({instance['description']})" if instance["description"] else ""
    return f"{instance['path']}{description}  v{instance['version']} · {instance['language']} · {state}"


def print_list(reports: list[dict]) -> None:
    print(style.title("Installable systems"))
    if not reports:
        print(style.muted(f"  no systems in {to_stored_path(_systems.SYSTEMS_DIR)}"))
    for report in reports:
        installed = bool(report["instances"])
        print(style.hanging(f"  {style.symbol('ok' if installed else 'info')} ",
                            f"{style.paint(report['id'], 'bold')}  v{report['version']}  {style.muted(report['description'])}"))
        for instance in report["instances"]:
            print(style.hanging("      ", instance_line(instance)))
        if not installed:
            print(style.muted("      not installed"))
    print()


def option_summary(spec: dict, locales: list[str]) -> str:
    """Una opción de instalación en una línea: sus valores posibles (o su tipo), su valor por defecto y su descripción."""
    kind = spec.get("type", "text")
    if kind == "choice":
        values = " | ".join(locales if spec.get("from") == "locales" else spec.get("options", []))
    elif kind == "workflow":
        values = " | ".join([*spec.get("presets", []), "@file.json"])
    elif kind == "map":
        values = "key:value pairs (comma separated)"
    elif kind == "timezone":
        values = "IANA time zone (Europe/Madrid, UTC...)"
    else:
        values = f"{kind}{' (comma separated)' if kind == 'list' else ''}"
    default = spec.get("default")
    default = "from the language" if isinstance(default, str) and default.startswith("locale:") else default
    default = f"this machine's ({machine_timezone()})" if kind == "timezone" and default == "machine" else default
    only = f" (only --{spec['only_for']})" if spec.get("only_for") else ""
    return f"{values}  default {default}{only}  {style.muted(spec.get('description', ''))}"


def print_status(report: dict) -> None:
    print(style.title(f"{report['name']} ({report['id']}) v{report['version']}"))
    print(style.label("plugin", "enabled" if report["plugin_enabled"] else style.paint("not enabled", "yellow")))
    if report["obsidian"] != "none":
        found = "installed" if report["obsidian_installed"] else style.paint("not found", "yellow")
        print(style.label("obsidian", f"{report['obsidian']} · {found}"))
    print(style.label("languages", ", ".join(report["locales"]) or "none"))
    print(style.label("permissions", describe_permissions(report["permissions"])))
    print(style.section("Install options"))
    for key, spec in report["options"].items():
        print(style.hanging(f"  {key}: ", option_summary(spec, report["locales"])))
    print(style.section("Instances"))
    if not report["instances"]:
        print(style.muted("  not installed"))
    for instance in report["instances"]:
        print(style.hanging("  ", instance_line(instance)))
        for migration in instance["pending_migrations"]:
            kind = "manual (MIGRATION.md)" if migration["manual"] else "migrate.py"
            print(style.hanging("      ", f"pending {migration['version']}: {kind}"))
        if instance["missing_plugins"]:
            print(style.hanging("      ", style.paint("Obsidian plugins missing: " + ", ".join(instance["missing_plugins"]), "yellow")))
    print()


def context_command_lines(manifest: Manifest, state: _systems.InstanceState) -> list[str]:
    """
    Líneas que añade el propio sistema al contexto (`context_command`, con la instancia y la carpeta de la sesión).
    Si el sistema no tiene, la instancia está rota, el comando falla o tarda más de 5 segundos, no añade nada.
    """
    if not manifest.context_command or not state.exists or not state.config:
        return []
    path = resolve(state.path)
    try:
        command = system_command(manifest, manifest.context_command, path, ("--path", str(path), "--cwd", os.getcwd()))
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
    except (SystemsError, subprocess.TimeoutExpired):
        return []
    return result.stdout.strip().splitlines() if result.returncode == 0 else []


def print_context(manifest: Manifest) -> None:
    """
    Hook UserPromptSubmit: el contexto del manifiesto con sus instancias, en el primer mensaje de la sesión.
    Sin instancias no imprime nada.
    """
    event = _hooks.read_event()
    if not _hooks.first_time_in_session(event, f"system-{manifest.id}"):
        return
    if os.path.isdir(_hooks.event_cwd(event)):
        os.chdir(_hooks.event_cwd(event))  # context_command recibe la carpeta de la sesión
    states = [_systems.instance_state(manifest, registered) for registered in Registry().instances(manifest.id)]
    if not states:
        return
    described = "; ".join(
        f"{state.path} ({state.description + ', ' if state.description else ''}notes in {(state.config or {}).get('language', '?')})"
        for state in states
    )
    lines = [manifest.context.replace("{instances}", described)]
    for state in states:
        lines += context_command_lines(manifest, state)
    outdated = [state.path for state in states if state.config and not state.up_to_date]
    if outdated:
        lines.append(f"Pending updates for {', '.join(outdated)}: offer the user the install-update-systems skill.")
    missing = [state.path for state in states if not state.exists or not state.config]
    if missing:
        lines.append(f"Broken instances (folder or config missing): {', '.join(missing)}.")
    _hooks.emit_context("\n".join(lines))


# --- Punto de entrada --------------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Gestiona los sistemas instalables de ~/.copilot/systems (solo para Copilot).")
    commands = parser.add_subparsers(dest="command", required=True)

    listing = commands.add_parser("list", help="sistemas disponibles e instalados")
    listing.add_argument("--json", action="store_true", help="salida en JSON")
    status = commands.add_parser("status", help="requisitos, opciones y estado de las instancias")
    status.add_argument("system", nargs="?", help="sin él, todos los sistemas")
    status.add_argument("--json", action="store_true", help="salida en JSON")

    install_cmd = commands.add_parser("install", help="crea o adopta una instancia y activa el plugin")
    install_cmd.add_argument("system")
    install_cmd.add_argument("--path", required=True, help="carpeta de la instancia")
    mode = install_cmd.add_mutually_exclusive_group(required=True)
    mode.add_argument("--new", action="store_const", dest="mode", const="new", help="crea la carpeta (vacía o sin crear)")
    mode.add_argument("--adopt", action="store_const", dest="mode", const="adopt", help="usa una carpeta que ya existe")
    install_cmd.add_argument("--description", default="", help="qué contiene la instancia, por ejemplo 'trabajo'")
    install_cmd.add_argument("--option", action="append", default=[], metavar="CLAVE=VALOR", help="opción del manifiesto (repetible)")
    install_cmd.add_argument("--dry-run", action="store_true", help="enseña los pasos sin hacer nada")

    uninstall_cmd = commands.add_parser("uninstall", help="quita instancias del registro y sus permisos")
    uninstall_cmd.add_argument("system")
    uninstall_cmd.add_argument("--path", help="solo esta instancia")
    uninstall_cmd.add_argument("--dry-run", action="store_true", help="enseña los pasos sin hacer nada")

    commands.add_parser("enable", help="vuelve a activar el plugin de un sistema instalado").add_argument("system")

    configure_cmd = commands.add_parser("configure", help="cambia opciones de una instancia ya instalada")
    configure_cmd.add_argument("system")
    configure_cmd.add_argument("--path", help="instancia (obligatoria si hay varias)")
    configure_cmd.add_argument("--option", action="append", default=[], metavar="CLAVE=VALOR", help="opción a cambiar (repetible)")
    configure_cmd.add_argument("--dry-run", action="store_true", help="enseña los cambios sin hacer nada")

    migrate_cmd = commands.add_parser("migrate", help="aplica las migraciones pendientes")
    migrate_cmd.add_argument("system")
    migrate_cmd.add_argument("--path", help="solo esta instancia")
    migrate_cmd.add_argument("--dry-run", action="store_true", help="ejecuta migrate.py en modo prueba y no cambia la versión")

    marked = commands.add_parser("mark-migrated", help="registra una migración manual ya hecha")
    marked.add_argument("system")
    marked.add_argument("--path", help="instancia (obligatoria si hay varias)")
    marked.add_argument("--version", required=True)

    snap = commands.add_parser("snapshot", help="commit local de los cambios de una instancia")
    snap.add_argument("system")
    snap.add_argument("--path", help="instancia (obligatoria si hay varias)")
    snap.add_argument("-m", "--message", required=True)

    commands.add_parser("context", help="hook UserPromptSubmit del plugin").add_argument("system")
    return parser.parse_args()


def run_command(args: argparse.Namespace) -> None:
    """Ejecuta el subcomando elegido."""
    if args.command == "list":
        reports = [system_report(manifest, Registry()) for manifest in _systems.available_systems().values()]
        if args.json:
            print(json.dumps(reports, indent=2, ensure_ascii=False))
        else:
            print_list(reports)
        return
    if args.command == "status":
        manifests = [_systems.load_system(args.system)] if args.system else list(_systems.available_systems().values())
        reports = [system_report(manifest, Registry()) for manifest in manifests]
        if args.json:
            print(json.dumps(reports, indent=2, ensure_ascii=False))
        else:
            for report in reports:
                print_status(report)
        return

    manifest = _systems.load_system(args.system)
    if args.command == "install":
        install(manifest, args.path, args.mode, args.description, args.option, args.dry_run)
    elif args.command == "uninstall":
        uninstall(manifest, args.path, args.dry_run)
    elif args.command == "enable":
        enable(manifest)
    elif args.command == "configure":
        configure(manifest, args.path, args.option, args.dry_run)
    elif args.command == "migrate":
        migrate(manifest, args.path, args.dry_run)
    elif args.command == "mark-migrated":
        mark_migrated(manifest, args.path, args.version)
    elif args.command == "snapshot":
        snapshot(manifest, args.path, args.message)
    elif args.command == "context":
        print_context(manifest)


def main() -> None:
    # Línea a línea aunque la salida vaya a una tubería (Copilot), para que no se desordene con stderr
    sys.stdout.reconfigure(line_buffering=True)
    args = parse_args()
    try:
        run_command(args)
    except SystemsError as error:
        if args.command == "context":
            # Un hook no debe llenar la sesión de errores: un aviso corto y sin bloquear
            print(f"systems context ({args.system}) failed: {error}", file=sys.stderr)
            return
        print(style.error(str(error)), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
