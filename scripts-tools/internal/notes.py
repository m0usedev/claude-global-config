#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Lee los metadatos de cualquier nota Markdown sin cargar su cuerpo, y gestiona los catálogos compartidos del vault.

Es la herramienta de la regla «metadatos antes que la nota»: Copilot mira primero solo los campos que necesita,
después todos los metadatos si hace falta, y solo al final lee el cuerpo, empezando en la línea que indica body_line.
Sirve para cualquier nota, sea o no de un sistema instalado.

Uso:
  notes.py meta RUTA... [--fields CAMPO,CAMPO] [--where CAMPO=VALOR]... [--term TÉRMINO]... [--recursive] [--json]
      Con una nota: su body_line (primera línea del cuerpo), su número de líneas y sus metadatos (solo los campos
      de --fields, si se dan). Con una carpeta: una línea por nota con esos campos (--recursive entra en subcarpetas).
      --where deja solo las notas cuyo campo tiene ese valor (sin distinguir mayúsculas ni tildes; un enlace
      [[término]] cuenta por su nombre, y en un vault con catálogos el valor vale también por cualquiera de los
      alias de su término). --term deja solo las notas que enlazan un término de los catálogos (o uno de sus
      alias) en cualquier propiedad, se llame como se llame en cada sistema (proyectos en docs, proyecto en
      tareas). Con varios filtros, tienen que cumplirse todos. Para ver todo lo de un proyecto en docs, tareas y
      bitácora: notes.py meta VAULT --recursive --term java-test --fields descripcion
  notes.py catalog list [TIPO] [--path VAULT] [--json]
      Sin tipo, los catálogos con su descripción; con tipo, sus términos con su descripción y sus alias.
  notes.py catalog new-type TIPO --description TEXTO [--path VAULT]
      Crea un catálogo nuevo (por ejemplo Clientes) con su índice.
  notes.py catalog add TIPO NOMBRE [--description TEXTO] [--alias A]... [--field CLAVE=VALOR]... [--from CARPETA]
                       [--path VAULT]
      Añade un término a un catálogo (con id y fechas) y pone al día su índice. Los alias son otras formas de
      escribirlo: un valor que coincide con un alias se resuelve al término. --from, solo en el catálogo de
      proyectos, es la carpeta del código del proyecto: guarda su repo y, si se llama distinto, el nombre de la
      carpeta como alias, para reconocerlo en cualquier equipo (las rutas no se guardan, son de cada equipo).
  notes.py catalog current [--cwd CARPETA] [--json] [--path VAULT]
      El proyecto de código de la carpeta (por defecto, la actual), su repo y su término del catálogo de
      proyectos: el que tiene ese repo o, si no, el que se llama como la carpeta o la tiene como alias.
  notes.py catalog set TIPO NOMBRE CLAVE=VALOR... [--path VAULT]
      Cambia propiedades de un término: description, aliases (separados por comas) u otra por su nombre.
  notes.py catalog rename TIPO VIEJO NUEVO [--dry-run] [--path VAULT]
      Renombra un término y todos los enlaces a él en las notas del vault, de cualquier sistema. El nombre viejo
      queda como alias.
  notes.py catalog refresh [--path VAULT]      da id y fechas a los términos que no tienen y vuelve a generar los
                                               índices de los catálogos
  notes.py catalog check [--path VAULT]        lo que falta: descripciones, ids, alias repetidos e índices
                                               desactualizados

Sin --path, los catálogos son los del vault de los sistemas instalados que los usan (docs, tasks).

Se llama por su ruta: python3 ~/.copilot/scripts-tools/internal/notes.py <subcomando>
Solo usa la librería estándar.
"""

# Los módulos compartidos (_frontmatter, _notes, _shared_catalogs...) viven en tools/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "tools"))

import argparse
import json
from pathlib import Path

import _systems
from _frontmatter import FENCE, FrontmatterError, parse
from _notes import NoteError, find_notes, linked_names
from _paths import resolve, to_stored_path
from _shared_catalogs import CATALOG_SYSTEMS, CatalogError, Catalogs, fold


class NotesError(Exception):
    """Una ruta no existe o los datos dados no sirven."""


# --- meta ---------------------------------------------------------------------------------------

def read_metadata(path: Path) -> dict:
    """Metadatos de una nota sin interpretar su cuerpo: líneas del frontmatter, entradas, body_line y número de líneas."""
    lines = path.read_text(errors="replace").split("\n")
    total = len(lines) - (1 if lines and lines[-1] == "" else 0)
    if not lines or lines[0].strip() != FENCE:
        return {"path": path, "body_line": 1, "lines": total, "entries": [], "has_metadata": False}
    closing = next((index for index, line in enumerate(lines[1:], start=1) if line.strip() == FENCE), None)
    if closing is None:
        raise FrontmatterError(f"{path}: the frontmatter is not closed with ---")
    return {"path": path, "body_line": closing + 2, "lines": total, "entries": parse(lines[1:closing]),
            "has_metadata": True}


def entry_value(entry) -> object:
    return entry.value if entry.known else "\n".join(entry.raw)


def selected(entries: list, fields: list[str]) -> list:
    if not fields:
        return entries
    wanted = {field.lower() for field in fields}
    return [entry for entry in entries if entry.key.lower() in wanted]


def short_value(value: object) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return "" if value is None else str(value)


def print_note_meta(data: dict, fields: list[str], shown_path: str) -> None:
    """Una nota: cabecera con body_line y líneas, y sus metadatos tal como están escritos."""
    print(f"{shown_path}  (body_line {data['body_line']}, {data['lines']} lines)")
    if not data["has_metadata"]:
        print("  no metadata: read the note itself")
        return
    entries = selected(data["entries"], fields)
    for entry in entries:
        print("\n".join(f"  {line}" for line in entry.raw) if entry.raw else f"  {entry.key}: {short_value(entry.value)}")
    missing = [field for field in fields if field.lower() not in {entry.key.lower() for entry in entries}]
    if missing:
        print(f"  missing: {', '.join(missing)}")


def folder_line(data: dict, fields: list[str], shown_path: str) -> str:
    """Una nota de una carpeta en una línea: ruta, body_line y los campos pedidos (o todos)."""
    if not data["has_metadata"]:
        return f"{shown_path} (body_line 1, {data['lines']} lines): no metadata"
    entries = selected(data["entries"], fields)
    values = "; ".join(f"{entry.key}: {short_value(entry_value(entry))}" for entry in entries)
    return f"{shown_path} (body_line {data['body_line']}): {values or '-'}"


def to_json(data: dict, fields: list[str], shown_path: str) -> dict:
    entries = selected(data["entries"], fields)
    return {"path": shown_path, "body_line": data["body_line"], "lines": data["lines"],
            "metadata": {entry.key: entry_value(entry) for entry in entries}}


def catalogs_around(path: Path) -> Catalogs | None:
    """Los catálogos del vault que contiene `path` (la carpeta con la config de docs o tasks), si tiene."""
    for folder in [path, *path.parents] if path.is_dir() else list(path.parents):
        for system_id in CATALOG_SYSTEMS:
            labels = ((_systems.read_instance_config(folder, system_id) or {}).get("labels", {}).get("catalog"))
            if labels:
                return Catalogs(folder, labels)
    return None


def where_filters(pairs: list[str], path: Path) -> list[tuple[str, set[str]]]:
    """
    Los filtros de --where: el campo y los valores que valen (plegados). Si el vault tiene catálogos y el valor es un
    término o un alias, valen el término y todos sus alias.
    """
    catalogs = catalogs_around(path) if pairs else None
    filters = []
    for pair in pairs:
        key, separator, value = pair.partition("=")
        if not separator or not key.strip() or not value.strip():
            raise NotesError(f"--where '{pair}' is not in FIELD=VALUE format")
        accepted = {fold(value)}
        for catalog in (catalogs.types() if catalogs else []):
            term = catalogs.resolve(catalog, value)
            if term:
                accepted |= {fold(term.stem), *(fold(alias) for alias in catalogs.aliases_of(term))}
        filters.append((key.strip().lower(), accepted))
    return filters


def term_filters(terms: list[str], path: Path) -> list[tuple[None, set[str]]]:
    """Los filtros de --term: el término (de cualquier catálogo del vault) y sus alias, plegados."""
    if not terms:
        return []
    catalogs = catalogs_around(path)
    if catalogs is None:
        raise NotesError(f"{to_stored_path(path)} isn't in a vault with catalogs: use --where")
    filters = []
    for term_name in terms:
        found = [term for catalog in catalogs.types() if (term := catalogs.resolve(catalog, term_name))]
        if not found:
            raise NotesError(f"'{term_name}' is not a term of any catalog (catalog list shows them)")
        filters.append((None, {name for term in found
                               for name in (fold(term.stem), *(fold(alias) for alias in catalogs.aliases_of(term)))}))
    return filters


def item_names(value: object) -> set[str]:
    """Los nombres de un valor de propiedad, plegados: los de sus [[enlaces]] o el texto tal cual."""
    items = value if isinstance(value, list) else [] if value is None else [value]
    return {fold(name) for item in items for name in (linked_names(str(item)) or [str(item)])}


def matches(data: dict, filters: list[tuple[str | None, set[str]]]) -> bool:
    """
    Si una nota cumple todos los filtros: el campo tiene un valor (o un [[enlace]]) de los aceptados; sin campo
    (--term), cualquier propiedad enlaza uno de ellos.
    """
    values = {entry.key.lower(): entry_value(entry) for entry in data["entries"]}
    for key, accepted in filters:
        if key is None:
            linked = {fold(name) for value in values.values()
                      for item in (value if isinstance(value, list) else [value]) for name in linked_names(str(item))}
            if not linked & accepted:
                return False
        elif not item_names(values.get(key)) & accepted:
            return False
    return True


def command_meta(args: argparse.Namespace) -> None:
    fields = [field.strip() for field in (args.fields or "").split(",") if field.strip()]
    results = []
    for raw in args.paths:
        path = resolve(raw)
        filters = (where_filters(args.where, path) + term_filters(args.term, path)) if path.exists() else []
        if path.is_dir():
            notes = find_notes(path, recursive=args.recursive)
            entries = [(read_metadata(note), note.relative_to(path).as_posix()) for note in notes]
            entries = [(data, shown) for data, shown in entries if matches(data, filters)]
            if args.json:
                results += [to_json(data, fields, shown) for data, shown in entries]
            else:
                print(f"{to_stored_path(path)}/  ({len(entries)} notes)")
                for data, shown in entries:
                    print(f"  {folder_line(data, fields, shown)}")
        elif path.is_file():
            data = read_metadata(path)
            if not matches(data, filters):
                continue
            if args.json:
                results.append(to_json(data, fields, raw))
            else:
                print_note_meta(data, fields, raw)
        else:
            raise NotesError(f"{raw} doesn't exist")
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False, default=str))


# --- catalog ------------------------------------------------------------------------------------

def catalogs_from(path_arg: str | None) -> Catalogs:
    """
    Los catálogos del vault de `--path` o, sin él, los del vault de las instancias instaladas que los usan.
    Las etiquetas (nombres de carpeta y campos) salen de la configuración de una de esas instancias.
    """
    registry = _systems.Registry()
    candidates = []
    for system_id in CATALOG_SYSTEMS:
        for registered in registry.instances(system_id):
            config = _systems.read_instance_config(registered.resolved(), system_id) or {}
            labels = config.get("labels", {}).get("catalog")
            if labels:
                candidates.append((registered.resolved(), labels))
    if path_arg:
        vault = resolve(path_arg)
        labels = next((labels for path, labels in candidates if path == vault), None)
        for system_id in CATALOG_SYSTEMS:
            labels = labels or ((_systems.read_instance_config(vault, system_id) or {}).get("labels", {}).get("catalog"))
        if not labels:
            raise NotesError(f"{to_stored_path(vault)} has no system with catalogs (docs 2.0 or tasks 1.4)")
        return Catalogs(vault, labels)
    vaults = {path for path, _ in candidates}
    if not vaults:
        raise NotesError("no installed system uses catalogs (docs 2.0 or tasks 1.4): apply their migrations")
    if len(vaults) > 1:
        raise NotesError(f"several vaults have catalogs: pass --path ({', '.join(to_stored_path(v) for v in sorted(vaults))})")
    vault = vaults.pop()
    return Catalogs(vault, next(labels for path, labels in candidates if path == vault))


def parse_pairs(pairs: list[str]) -> dict:
    values = {}
    for pair in pairs:
        key, separator, value = pair.partition("=")
        if not separator or not key.strip():
            raise NotesError(f"'{pair}' is not in key=value format")
        values[key.strip()] = value.strip() or None
    return values


def command_catalog(args: argparse.Namespace) -> None:
    catalogs = catalogs_from(args.path)
    action = args.catalog_command
    description_key = catalogs.field("description")
    if action == "list":
        if args.type:
            name = catalogs.require_type(args.type)
            rows = [{"term": path.stem, "description": catalogs.term_description(path),
                     "aliases": catalogs.aliases_of(path)} for path in catalogs.terms(name)]
        else:
            rows = []
            for name in catalogs.types():
                index = catalogs.index_path(name)
                meta = read_metadata(index) if index else {"entries": []}
                description = next((entry_value(e) for e in meta["entries"] if e.key == description_key), "")
                rows.append({"catalog": name, "terms": len(catalogs.terms(name)), "description": description or ""})
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        elif not rows:
            print("  none yet")
        else:
            for row in rows:
                label = row.get("term") or f"{row['catalog']} ({row['terms']} terms)"
                if row.get("aliases"):
                    label += f" (aliases: {', '.join(row['aliases'])})"
                print(f"  {label}: {row['description'] or '-'}")
    elif action == "new-type":
        if not catalogs.ensure_type(args.type, args.description):
            raise NotesError(f"the catalog {args.type} already exists")
        print(f"created {to_stored_path(catalogs.index_path(args.type))}")
    elif action == "add":
        extra, aliases = parse_pairs(args.field), args.alias
        if args.source:
            if fold(catalogs.require_type(args.type)) != fold(catalogs.labels["projects"]):
                raise NotesError(f"--from only applies to the {catalogs.labels['projects']} catalog")
            repository = catalogs.field("repository")
            values, aliases = catalogs.project_values(args.name, resolve(args.source), extra.get(repository) or "",
                                                      aliases)
            extra = {**extra, **values}
        path = catalogs.add_term(args.type, args.name, args.description, extra, aliases)
        print(f"created {to_stored_path(path)}")
    elif action == "current":
        project = catalogs.current_project(resolve(args.cwd))
        data = None if project is None else {
            "folder": to_stored_path(project.folder), "repository": project.repo or None,
            "catalog": catalogs.labels["projects"], "term": project.term.stem if project.term else None,
            "matched_by": project.matched_by or None}
        if args.json:
            print(json.dumps(data, indent=2, ensure_ascii=False))
        elif data is None:
            print("not in a code project (or inside the vault)")
        elif project.term:
            print(f"{data['folder']} ({data['repository'] or 'no repo'}) → {data['catalog']}/{data['term']} "
                  f"(by {project.matched_by})")
        else:
            print(f"{data['folder']} ({data['repository'] or 'no repo'}) has no term in {data['catalog']}: create it "
                  f"with notes.py catalog add {data['catalog']} \"<name>\" --from {data['folder']} --description ...")
    elif action == "set":
        for change in catalogs.set_term(args.type, args.name, parse_pairs(args.assignments)):
            print(f"set {change}")
    elif action == "rename":
        changed = catalogs.rename_term(args.type, args.old, args.new, args.dry_run)
        prefix = "[dry run] " if args.dry_run else ""
        print(f"{prefix}renamed {args.old} → {args.new}; links updated in {len(changed)} notes")
        for note in changed:
            print(f"  {note.relative_to(catalogs.vault).as_posix()}")
    elif action == "refresh":
        changed = catalogs.refresh()
        print("\n".join(f"updated {path}" for path in changed) or "indexes already up to date")
    elif action == "check":
        problems = catalogs.problems()
        if problems:
            print("\n".join(problems))


# --- Punto de entrada ------------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Metadatos de notas y catálogos compartidos (solo para Copilot).")
    commands = parser.add_subparsers(dest="command", required=True)

    meta = commands.add_parser("meta", help="metadatos de notas o carpetas, sin el cuerpo")
    meta.add_argument("paths", nargs="+", help="notas o carpetas")
    meta.add_argument("--fields", help="solo estos campos, separados por comas")
    meta.add_argument("--recursive", action="store_true", help="en una carpeta, también sus subcarpetas")
    meta.add_argument("--where", action="append", default=[], metavar="CAMPO=VALOR",
                      help="solo las notas con ese valor en el campo (repetible; resuelve alias de los catálogos)")
    meta.add_argument("--term", action="append", default=[], metavar="TÉRMINO",
                      help="solo las notas que enlazan ese término de los catálogos en cualquier propiedad (repetible)")
    meta.add_argument("--json", action="store_true", help="salida en JSON")

    catalog = commands.add_parser("catalog", help="catálogos compartidos del vault")
    catalog_commands = catalog.add_subparsers(dest="catalog_command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--path", help="vault (por defecto, el de los sistemas instalados)")
    listing = catalog_commands.add_parser("list", parents=[common], help="catálogos o términos de uno")
    listing.add_argument("type", nargs="?")
    listing.add_argument("--json", action="store_true", help="salida en JSON")
    new_type = catalog_commands.add_parser("new-type", parents=[common], help="crea un catálogo")
    new_type.add_argument("type")
    new_type.add_argument("--description", required=True)
    add = catalog_commands.add_parser("add", parents=[common], help="añade un término")
    add.add_argument("type")
    add.add_argument("name")
    add.add_argument("--description", default="")
    add.add_argument("--alias", action="append", default=[], help="otra forma de escribirlo (repetible)")
    add.add_argument("--field", action="append", default=[], metavar="CLAVE=VALOR", help="otra propiedad (repetible)")
    add.add_argument("--from", dest="source", default="", metavar="CARPETA",
                     help="catálogo de proyectos: la carpeta de su código, de la que salen su repo y un alias")
    current = catalog_commands.add_parser("current", parents=[common], help="el proyecto de una carpeta y su término")
    current.add_argument("--cwd", default=os.getcwd(), help="carpeta (por defecto, la actual)")
    current.add_argument("--json", action="store_true", help="salida en JSON")
    set_term = catalog_commands.add_parser("set", parents=[common], help="cambia propiedades de un término")
    set_term.add_argument("type")
    set_term.add_argument("name")
    set_term.add_argument("assignments", nargs="+", metavar="CLAVE=VALOR")
    rename = catalog_commands.add_parser("rename", parents=[common], help="renombra un término y sus enlaces")
    rename.add_argument("type")
    rename.add_argument("old")
    rename.add_argument("new")
    rename.add_argument("--dry-run", action="store_true", help="enseña qué cambiaría sin cambiar nada")
    catalog_commands.add_parser("refresh", parents=[common], help="vuelve a generar los índices")
    catalog_commands.add_parser("check", parents=[common], help="descripciones que faltan e índices desactualizados")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        if args.command == "meta":
            command_meta(args)
        else:
            command_catalog(args)
    except (NotesError, NoteError, CatalogError, FrontmatterError, _systems.SystemsError) as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
