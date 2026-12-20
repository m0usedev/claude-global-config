"""
Catálogos compartidos de un vault: listas centralizadas de valores que se repiten en notas de varios sistemas
(proyectos, tecnologías, contactos, clientes…). Son la única fuente de verdad de esos valores.

Cada catálogo es una carpeta dentro de la carpeta de catálogos del vault (`Catálogo/Proyectos/`), con una nota por
término y un índice (`index_catalog_g_<n>.md`) que lista sus términos con su descripción. La carpeta de catálogos
tiene su propio índice (`index_catalog_g_0000.md`) con los catálogos. Se crean cuando hacen falta: no hay una lista
fija. Las notas enlazan un término desde sus propiedades con `[[término]]`.

Cada término tiene id (`catalog_n_0001`), catálogo, descripción, alias (otras formas de escribirlo, que se resuelven
al término) y fechas de creación, de cambio y de cambio de los metadatos, más las propiedades que le añada cada
sistema (el repo de un proyecto, el rol de un contacto…). Un término de proyecto no guarda rutas, que son de cada
equipo: el proyecto en el que se trabaja se reconoce por su repo o por el nombre de su carpeta (`current_project`).

Los nombres de los campos y de la carpeta vienen de las etiquetas `catalog` de la instancia que lo usa, así que
salen en el idioma de las notas.

No es un comando: lo usan internal/notes.py y los scripts de los sistemas. Solo usa la librería estándar.
"""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from _frontmatter import Frontmatter, split_note
from _notes import (
    ChangeTracker, Note, NoteError, changed_parts, file_date, find_notes, linked_names, markdown_table,
    merge_property_types, move_files, relative_target, safe_filename, same_file, update_index_note,
)
import _systems
from _dates import now_stamp
from _paths import is_within
from _workspace import project_here, repo_name

INDEX_PREFIX = "index_catalog"
INDEX_FILE = re.compile(r"^index_(catalog_g_(\d{4,}))\.md$")
TERM_ID = re.compile(r"^catalog_n_(\d{4,})$")
BLOCK = "catalog:index"
# Etiquetas que necesita un catálogo (grupo `catalog` de los labels de la instancia)
LABEL_KEYS = ("folder", "id", "catalog", "group", "path", "description", "aliases", "parent_id", "parent", "content",
              "subgroups", "created", "modified", "metadata_modified", "terms", "types", "root_description",
              "no_description", "term_column", "description_column", "projects", "contacts", "repository")
# Sistemas cuya configuración trae las etiquetas de los catálogos
CATALOG_SYSTEMS = ("docs", "tasks")


class CatalogError(Exception):
    """Un catálogo o un término no existe, ya existe o tiene un nombre que no se puede usar."""


def now(vault: Path) -> str:
    """La hora actual en la zona del vault, como se escribe en las notas."""
    return now_stamp(vault)


def fold(text: str) -> str:
    """Un nombre para compararlo sin distinguir mayúsculas ni tildes (Tecnologias = Tecnologías)."""
    return "".join(char for char in unicodedata.normalize("NFKD", text.strip().lower()) if not unicodedata.combining(char))


def is_index(path: Path) -> bool:
    return path.name.startswith(INDEX_PREFIX)


def clean_name(value: str) -> str:
    """El nombre de un término a partir de `[[nombre]]`, `[[nombre|texto]]` o el texto tal cual."""
    return (linked_names(str(value)) or [str(value)])[0].strip()


@dataclass
class CurrentProject:
    """El proyecto de código de una carpeta, su repo y su término del catálogo de proyectos (None si no tiene)."""
    folder: Path
    repo: str
    term: Path | None
    matched_by: str  # "repository", "name" o "" sin término


class Catalogs:
    """
    Los catálogos de un vault. `labels` es el grupo `catalog` de las etiquetas de la instancia. Lo que escriben se
    apunta en el ChangeTracker del vault, para distinguirlo de lo que se edita a mano; `on_write` cambia eso.
    `descriptions` son las descripciones por defecto de los catálogos que crea un sistema (catalog_descriptions de
    sus labels): las usa el índice de un catálogo que se crea sin descripción.
    """

    def __init__(self, vault: Path, labels: dict, on_write: Callable[[list[Path]], None] | None = None,
                 descriptions: dict | None = None):
        missing = [key for key in LABEL_KEYS if key not in labels]
        if missing:
            raise CatalogError(f"the instance has no catalog labels for: {', '.join(missing)} (apply its migrations)")
        self.vault = vault
        self.labels = labels
        self.root = vault / labels["folder"]
        self.descriptions = descriptions or {}
        self.tracker = ChangeTracker(vault)
        self.on_write = on_write or self.tracker.record

    def field(self, key: str) -> str:
        return self.labels[key]

    def written(self, paths: list) -> None:
        self.on_write([Path(path) for path in paths if path])

    def is_term(self, path: Path) -> bool:
        """Si una ruta es la nota de un término (dentro de la carpeta de un catálogo, y no su índice)."""
        return (path.suffix == ".md" and not is_index(path) and path.parent.parent.resolve() == self.root.resolve()
                and path.parent.name in self.types())

    def tracked(self) -> list[Path]:
        """Los archivos de los catálogos cuyos cambios hechos a mano se vigilan: términos e índices."""
        return self.all_terms() + self.indexes()

    def ensure_reviewed(self, paths: list[Path]) -> None:
        """No deja escribir un término editado a mano sin revisar: se perdería la revisión de ese cambio."""
        pending = self.tracker.unreviewed(paths)
        if pending:
            names = ", ".join(path.relative_to(self.vault).as_posix() for path in pending)
            raise CatalogError(f"{names} changed outside the scripts and isn't reviewed yet: look at the change "
                               "(docs.py changes, or the diff of the file) and touch it before changing it")

    def touch_term(self, path: Path, metadata_only: bool = False) -> list[str]:
        """
        Pone las fechas de un término editado sin pasar por los scripts: `modified` si cambió su cuerpo,
        `metadata_modified` si cambiaron sus propiedades. La fecha es la del archivo (la de la edición). Pone al día
        el índice de su catálogo. Devuelve los campos que cambió.
        """
        text = path.read_text()
        ignored = {self.field("created"), self.field("modified"), self.field("metadata_modified")}
        body_changed, meta_changed = changed_parts(self.tracker.baseline(path), text, ignored, metadata_only)
        note = Note.read(path)
        stamp, done = self.tracker.edit_date(path), []
        if body_changed:
            note.frontmatter.set(self.field("modified"), stamp)
            done.append(self.field("modified"))
        if meta_changed:
            note.frontmatter.set(self.field("metadata_modified"), stamp)
            done.append(self.field("metadata_modified"))
        if done:
            note.save()
        self.written([path])
        self.refresh_type(path.parent.name)
        return done

    # Catálogos y términos

    def types(self) -> list[str]:
        if not self.root.is_dir():
            return []
        return sorted(path.name for path in self.root.iterdir() if path.is_dir() and not path.name.startswith("."))

    def type_folder(self, type_name: str) -> Path:
        return self.root / safe_filename(type_name)

    def require_type(self, type_name: str) -> str:
        """El nombre exacto de un catálogo (sin distinguir mayúsculas). Lanza si no existe."""
        found = next((name for name in self.types() if fold(name) == fold(type_name)), None)
        if found is None:
            raise CatalogError(f"there is no catalog '{type_name}'. Catalogs: {', '.join(self.types()) or 'none yet'}")
        return found

    def index_path(self, type_name: str | None = None) -> Path | None:
        """El índice de un catálogo (o de la carpeta de catálogos), o None si todavía no tiene."""
        folder = self.root if type_name is None else self.type_folder(type_name)
        found = sorted(path for path in folder.glob(f"{INDEX_PREFIX}_g_*.md") if INDEX_FILE.match(path.name)) \
            if folder.is_dir() else []
        return found[0] if found else None

    def indexes(self) -> list[Path]:
        return [index for index in [self.index_path()] + [self.index_path(name) for name in self.types()] if index]

    def next_index_path(self, folder: Path) -> Path:
        numbers = [int(INDEX_FILE.match(index.name).group(2)) for index in self.indexes()]
        number = 0 if folder == self.root else max(numbers + [0]) + 1
        return folder / f"{INDEX_PREFIX}_g_{number:04d}.md"

    def terms(self, type_name: str) -> list[Path]:
        """Notas de los términos de un catálogo, sin su índice."""
        folder = self.type_folder(self.require_type(type_name))
        return [path for path in find_notes(folder, recursive=False) if not is_index(path)]

    def all_terms(self) -> list[Path]:
        return [path for name in self.types() for path in self.terms(name)]

    def meta(self, path: Path) -> Frontmatter:
        try:
            return split_note(path.read_text())[0]
        except (OSError, NoteError, ValueError):
            return Frontmatter()

    def aliases_of(self, path: Path) -> list[str]:
        return [str(alias) for alias in self.meta(path).get_list(self.field("aliases"))]

    def find_term(self, type_name: str, name: str) -> Path | None:
        """La nota de un término por su nombre exacto (sin distinguir mayúsculas; acepta `[[nombre]]`), o None."""
        wanted = fold(clean_name(name))
        return next((path for path in self.terms(type_name) if fold(path.stem) == wanted), None)

    def find_by_alias(self, type_name: str, name: str) -> Path | None:
        """El término que tiene `name` como alias (sin distinguir mayúsculas), o None."""
        wanted = fold(clean_name(name))
        return next((path for path in self.terms(type_name)
                     if wanted in (fold(alias) for alias in self.aliases_of(path))), None)

    def resolve(self, type_name: str, name: str) -> Path | None:
        """El término de un valor: por su nombre o, si no, por uno de sus alias."""
        return self.find_term(type_name, name) or self.find_by_alias(type_name, name)

    def term_names(self, type_name: str) -> list[str]:
        return [path.stem for path in self.terms(type_name)]

    def names_of(self, term: Path) -> set[str]:
        """El nombre de un término y sus alias, plegados: los valores que cuentan como ese término."""
        return {fold(term.stem), *(fold(alias) for alias in self.aliases_of(term))}

    def linking(self, notes: list[Path], term: Path) -> list[Path]:
        """De `notes`, las que enlazan el término (o uno de sus alias) en cualquier propiedad."""
        names = self.names_of(term)
        found = []
        for note in notes:
            values = self.meta(note).to_dict().values()
            linked = {fold(name) for value in values for item in (value if isinstance(value, list) else [value])
                      for name in linked_names(str(item))}
            if linked & names:
                found.append(note)
        return found

    # El proyecto en el que se trabaja

    def project_term(self, folder: Path, repo: str) -> tuple[Path | None, str]:
        """
        El término del catálogo de proyectos de una carpeta de código: el que tiene su repo y, si no hay, el que se
        llama como la carpeta o la tiene como alias. Devuelve el término y por qué coincide.
        """
        catalog = self.labels["projects"]
        if catalog not in self.types():
            return None, ""
        if repo:
            wanted = fold(repo_name(repo))
            for term in self.terms(catalog):
                value = self.meta(term).get(self.field("repository"))
                if value and fold(repo_name(str(value))) == wanted:
                    return term, "repository"
        term = self.resolve(catalog, folder.name)
        return (term, "name") if term else (None, "")

    def current_project(self, cwd: Path) -> CurrentProject | None:
        """El proyecto de código en el que está `cwd` y su término. None fuera de un proyecto o dentro del vault."""
        if is_within(cwd.resolve(), self.vault.resolve()):
            return None
        found = project_here(cwd)
        if found is None:
            return None
        folder, repo = found
        term, matched_by = self.project_term(folder, repo)
        return CurrentProject(folder, repo, term, matched_by)

    def project_values(self, name: str, folder: Path, repo: str = "", aliases: list[str] = ()) -> tuple[dict, list[str]]:
        """
        Lo que se guarda de una carpeta de código al crear su término: el repo (el dado o el de la carpeta) y, si la
        carpeta no se llama como el término, su nombre como alias, para reconocerla en cualquier equipo.
        """
        repo = repo or (project_here(folder) or (folder, ""))[1]
        aliases = list(aliases)
        if fold(folder.name) not in {fold(name), *(fold(alias) for alias in aliases)}:
            aliases.append(folder.name)
        return {self.field("repository"): repo_name(repo) if repo else None}, aliases

    def check_values(self, type_name: str, values: list) -> list[str]:
        """
        Problemas de los valores de un campo ligado a un catálogo: los que no son un término, y los que son un alias
        de un término (con el término que hay que poner en su lugar).
        """
        problems = []
        for value in values:
            name = clean_name(value)
            if self.find_term(type_name, name):
                continue
            canonical = self.find_by_alias(type_name, name)
            problems.append(f"{name} (an alias: use [[{canonical.stem}]])" if canonical else name)
        return problems

    def next_term_id(self) -> str:
        used = [str(self.meta(path).get(self.field("id")) or "") for path in self.all_terms()]
        numbers = [int(match.group(1)) for value in used if (match := TERM_ID.match(value))]
        return f"catalog_n_{max(numbers, default=0) + 1:04d}"

    # Crear, cambiar y renombrar

    def ensure_type(self, type_name: str, description: str = "", dry_run: bool = False) -> bool:
        """
        Crea un catálogo (carpeta e índice) si no existe, y pone al día el índice de la carpeta de catálogos. Una
        carpeta que ya existe sin índice (creada por un instalador, por ejemplo) recibe su índice con la descripción.
        Devuelve si creó algo.
        """
        name = safe_filename(type_name)
        existing = next((found for found in self.types() if fold(found) == fold(name)), None)
        if existing and self.index_path(existing):
            return False
        name = existing or name
        description = description or self.descriptions.get(name, "")
        if not dry_run:
            self.merge_property_types()
            if self.index_path() is None:
                self.root.mkdir(parents=True, exist_ok=True)
                self.refresh_root()
            self.type_folder(name).mkdir(parents=True, exist_ok=True)
            self.refresh_type(name, description=description)
            self.refresh_root()
        return True

    def term_frontmatter(self, type_name: str, values: dict, extra: dict, created: str, modified: str) -> Frontmatter:
        """Las propiedades de un término en su orden: las comunes, las del sistema que lo usa y las fechas."""
        head = {self.field("id"): values.get("id"), self.field("catalog"): type_name,
                self.field("description"): values.get("description") or None,
                self.field("aliases"): values.get("aliases") or []}
        tail = {self.field("created"): created, self.field("modified"): modified,
                self.field("metadata_modified"): values.get("metadata_modified") or modified}
        return Frontmatter.from_dict({**head, **{k: v for k, v in extra.items() if k not in head and k not in tail},
                                      **tail})

    def add_term(self, type_name: str, name: str, description: str = "", extra: dict | None = None,
                 aliases: list[str] = ()) -> Path:
        """Crea la nota de un término y pone al día el índice del catálogo. El catálogo tiene que existir."""
        type_name = self.require_type(type_name)
        existing = self.resolve(type_name, name)
        if existing:
            raise CatalogError(f"'{name}' is already in the catalog {type_name}"
                               + (f" (as an alias of {existing.stem})" if existing.stem.lower() != clean_name(name).lower() else ""))
        path = self.type_folder(type_name) / f"{safe_filename(name)}.md"
        stamp = now(self.vault)
        frontmatter = self.term_frontmatter(type_name, {"id": self.next_term_id(), "description": description.strip(),
                                                        "aliases": list(aliases)}, extra or {}, stamp, stamp)
        Note(path, frontmatter, "").save()
        self.written([path])
        self.refresh_type(type_name)
        return path

    def set_term(self, type_name: str, name: str, values: dict) -> list[str]:
        """
        Cambia propiedades de un término (`description`, `aliases` como lista, o cualquier otra por su nombre; vacío
        quita las que no son comunes). Pone su fecha de cambio de metadatos y el índice. Devuelve lo que cambió.
        """
        type_name = self.require_type(type_name)
        path = self.find_term(type_name, name)
        if path is None:
            raise CatalogError(f"'{name}' is not in the catalog {type_name}")
        self.ensure_reviewed([path])
        note = Note.read(path)
        changes = []
        for key, value in values.items():
            key = next((canonical for canonical in ("description", "aliases") if key in (canonical, self.field(canonical))), key)
            if key in ("id", "catalog", "created", "modified", "metadata_modified") or key in (
                    self.field(name) for name in ("id", "catalog", "created", "modified", "metadata_modified")):
                raise CatalogError(f"{key} is set by the scripts")
            label = self.field(key) if key in ("description", "aliases") else key
            if key == "aliases":
                value = [item.strip() for item in str(value or "").split(",") if item.strip()]
            if value in (None, "") and key not in ("description",):
                note.frontmatter.remove(label)
            else:
                note.frontmatter.set(label, value or None)
            changes.append(f"{label} = {value}")
        note.frontmatter.set(self.field("metadata_modified"), now(self.vault))
        note.save()
        self.written([path])
        self.refresh_type(type_name)
        return changes

    def rename_term(self, type_name: str, old: str, new: str, dry_run: bool = False) -> list[Path]:
        """
        Renombra un término: su nota y todos los enlaces a él en las notas del vault, de cualquier sistema
        (`[[viejo]]` en las propiedades y enlaces Markdown en el cuerpo). El nombre viejo pasa a ser un alias.
        Devuelve las notas que cambian (sin contar el término), con su ruta nueva. Las que estaban revisadas siguen
        revisadas, con su fecha de cambio de metadatos al día; las editadas a mano siguen pendientes de revisar.
        """
        type_name = self.require_type(type_name)
        source = self.find_term(type_name, old)
        if source is None:
            raise CatalogError(f"'{old}' is not in the catalog {type_name}")
        self.ensure_reviewed([source])
        target = source.with_name(f"{safe_filename(new)}.md")
        if target.exists() and not same_file(source, target):
            raise CatalogError(f"'{new}' is already in the catalog {type_name}")
        planned = [path for path in move_files(self.vault, {source: target}, True) if path.resolve() != source.resolve()]
        if dry_run:
            return planned
        # The notes whose links change stay reviewed if they were: the script changed them, not the user
        pending = {path.resolve() for path in self.tracker.unreviewed(planned)}
        changed = [path for path in move_files(self.vault, {source: target}) if path.resolve() != source.resolve()]
        stamp = now(self.vault)
        for path in changed:
            if path.resolve() in pending or not path.is_file():
                continue
            linking = Note.read(path)
            if self.field("metadata_modified") in linking.frontmatter.keys():
                linking.frontmatter.set(self.field("metadata_modified"), stamp)
                linking.save()
            self.tracker.record([path])
        note = Note.read(target)
        aliases = [alias for alias in self.aliases_of(target) if alias.lower() != new.lower()]
        if fold(source.stem) != fold(new) and source.stem.lower() not in (alias.lower() for alias in aliases):
            aliases.append(source.stem)
        note.frontmatter.set(self.field("aliases"), aliases)
        note.frontmatter.set(self.field("metadata_modified"), stamp)
        note.save()
        self.written([target])
        self.refresh_type(type_name)
        return changed

    def normalize_terms(self, type_name: str, dry_run: bool = False) -> list[Path]:
        """
        Da las propiedades comunes a los términos que no las tienen (notas creadas a mano o traídas por una
        migración): id, catálogo, descripción, alias y fechas (las del archivo). Lo que ya tienen no cambia.
        """
        changed = []
        for path in self.terms(type_name):
            frontmatter, body = split_note(path.read_text())
            if frontmatter.get(self.field("id")) and frontmatter.get(self.field("created")):
                continue
            changed.append(path)
            if dry_run:
                continue
            existing = frontmatter.to_dict()
            stamp = file_date(path)
            values = {"id": existing.get(self.field("id")) or self.next_term_id(),
                      "description": existing.get(self.field("description")),
                      "aliases": existing.get(self.field("aliases"))}
            Note(path, self.term_frontmatter(type_name, values, existing, existing.get(self.field("created")) or stamp,
                                             existing.get(self.field("modified")) or stamp), body).save()
            self.written([path])
        return changed

    def merge_property_types(self) -> bool:
        """Tipos de las propiedades de los catálogos para Obsidian: fechas con hora, y alias, contenido y subgrupos
        como listas (ver _notes.merge_property_types)."""
        wanted = {self.field(key): "datetime" for key in ("created", "modified", "metadata_modified")}
        wanted.update({self.field(key): "multitext" for key in ("aliases", "content", "subgroups")})
        return merge_property_types(self.vault, wanted)

    # Índices

    def term_description(self, path: Path) -> str:
        return str(self.meta(path).get(self.field("description")) or "")

    def refresh_type(self, type_name: str, description: str = "", dry_run: bool = False) -> bool:
        """Genera el índice de un catálogo: sus términos con la descripción de cada uno. Devuelve si cambió."""
        index = self.index_path(type_name)
        path = index or self.next_index_path(self.type_folder(type_name))
        root_index = self.index_path()
        terms = self.terms(type_name)
        rows = [[f"[{term.stem}]({relative_target(term, path)})",
                 self.term_description(term) or self.labels["no_description"]] for term in terms]
        block = f"## {self.labels['terms']}\n\n" + (
            markdown_table([self.labels["term_column"], self.labels["description_column"]], rows)
            if rows else self.labels["no_description"])
        values = {
            self.field("id"): INDEX_FILE.match(path.name).group(1),
            self.field("group"): type_name,
            self.field("path"): path.parent.relative_to(self.vault).as_posix(),
        }
        if not index or description:
            values[self.field("description")] = description or None
        values.update({
            self.field("parent_id"): INDEX_FILE.match(root_index.name).group(1) if root_index else None,
            self.field("parent"): self.labels["folder"],
            self.field("content"): [term.name for term in terms],
        })
        changed = update_index_note(path, values, type_name, "", BLOCK, block, self.field("modified"),
                                    self.field("created"), now(self.vault), dry_run)
        if changed and not dry_run:
            self.written([path])
        return changed

    def refresh_root(self, dry_run: bool = False) -> bool:
        """Genera el índice de la carpeta de catálogos: los catálogos con la descripción de cada uno."""
        index = self.index_path()
        path = index or self.root / f"{INDEX_PREFIX}_g_0000.md"
        rows = []
        for name in self.types():
            type_index = self.index_path(name)
            description = str(self.meta(type_index).get(self.field("description")) or "") if type_index else ""
            target = relative_target(type_index, path) if type_index else relative_target(self.type_folder(name), path)
            rows.append([f"[{name}]({target})", description or self.labels["no_description"]])
        block = f"## {self.labels['types']}\n\n" + (
            markdown_table([self.labels["types"], self.labels["description_column"]], rows)
            if rows else self.labels["no_description"])
        values = {
            self.field("id"): INDEX_FILE.match(path.name).group(1),
            self.field("group"): self.labels["folder"],
            self.field("path"): self.labels["folder"],
        }
        if not index:
            values[self.field("description")] = self.labels["root_description"]
        values[self.field("subgroups")] = self.types()
        changed = update_index_note(path, values, self.labels["folder"], "", BLOCK, block, self.field("modified"),
                                    self.field("created"), now(self.vault), dry_run)
        if changed and not dry_run:
            self.written([path])
        return changed

    def refresh(self, dry_run: bool = False) -> list[str]:
        """
        Pone al día los catálogos: propiedades comunes de los términos que no las tienen y todos los índices.
        Devuelve lo que cambia, relativo al vault.
        """
        if not self.root.is_dir():
            return []
        changed = []
        if not dry_run and self.merge_property_types():
            changed.append(".obsidian/types.json")
        if self.index_path() is None:
            changed.append(f"{self.labels['folder']}/ (new index)")
            if not dry_run:
                self.refresh_root()
        for name in self.types():
            changed += [path.relative_to(self.vault).as_posix() for path in self.normalize_terms(name, dry_run)]
            index = self.index_path(name)
            if index is None:
                changed.append(f"{self.labels['folder']}/{name}/ (new index)")
            description = "" if index else self.descriptions.get(name, "")
            if self.refresh_type(name, description=description, dry_run=dry_run) and index:
                changed.append(index.relative_to(self.vault).as_posix())
        if self.refresh_root(dry_run) and self.index_path():
            changed.append(self.index_path().relative_to(self.vault).as_posix())
        return list(dict.fromkeys(changed))

    def problems(self) -> list[str]:
        """Lo que falta en los catálogos: descripciones, propiedades comunes e índices desactualizados."""
        found = []
        for name in self.types():
            index = self.index_path(name)
            if index is None or not self.meta(index).get(self.field("description")):
                found.append(f"catalog {name}: no {self.field('description')} in its index")
            for path in self.terms(name):
                meta = self.meta(path)
                if not meta.get(self.field("id")):
                    found.append(f"catalog {name}: term '{path.stem}' has no {self.field('id')} (run the catalog refresh)")
                if not meta.get(self.field("description")):
                    found.append(f"catalog {name}: term '{path.stem}' has no {self.field('description')}")
        aliases: dict[str, list[str]] = {}
        for name in self.types():
            for path in self.terms(name):
                for alias in self.aliases_of(path):
                    aliases.setdefault(f"{name}/{alias.lower()}", []).append(path.stem)
        found += [f"catalog {key.split('/')[0]}: alias '{key.split('/', 1)[1]}' is used by {', '.join(stems)}"
                  for key, stems in aliases.items() if len(stems) > 1]
        stale = self.refresh(dry_run=True)
        found += [f"catalog out of date: {path} (run the catalog refresh)" for path in stale]
        return found


def registered_catalogs() -> list[Catalogs]:
    """
    Los catálogos de cada vault con instancias instaladas que los usan (docs, tasks), uno por vault, con las
    etiquetas de la primera de esas instancias.
    """
    found: dict[Path, Catalogs] = {}
    registry = _systems.Registry()
    for system_id in CATALOG_SYSTEMS:
        for registered in registry.instances(system_id):
            vault = registered.resolved()
            config = _systems.read_instance_config(vault, system_id) or {}
            labels = config.get("labels", {})
            if vault not in found and labels.get("catalog"):
                try:
                    found[vault] = Catalogs(vault, labels["catalog"], descriptions=labels.get("catalog_descriptions"))
                except CatalogError:
                    continue
    return list(found.values())


def catalog_announcer(vault: Path) -> str | None:
    """
    El sistema que avisa en el contexto de sesión de lo que es de los catálogos y no de un sistema (por ejemplo,
    que el proyecto actual no tiene término), para que no lo repitan todos: el primero de CATALOG_SYSTEMS instalado
    en ese vault con etiquetas de catálogo.
    """
    registry = _systems.Registry()
    for system_id in CATALOG_SYSTEMS:
        if registry.find(system_id, vault.resolve()):
            config = _systems.read_instance_config(vault, system_id) or {}
            if config.get("labels", {}).get("catalog"):
                return system_id
    return None


def missing_project_line(catalogs: Catalogs, project: CurrentProject, create_hint: str) -> str:
    """La línea de contexto que dice que el proyecto actual no tiene término y cómo crearlo."""
    repo = f", repo {project.repo}" if project.repo else ""
    return (f"The current project ({project.folder.name}{repo}) has no term in the {catalogs.labels['projects']} "
            f"catalog of {catalogs.vault}. Offer the user once in this session to create it ({create_hint}); "
            "if they decline, don't offer it again.")


def catalogs_for(instance, on_write: Callable[[list[Path]], None] | None = None) -> Catalogs:
    """Los catálogos del vault de una instancia, con sus etiquetas. La instancia está en la raíz del vault."""
    labels = instance.config.get("labels", {}).get("catalog")
    if not labels:
        raise CatalogError(f"the {instance.system_id} instance has no catalog labels: apply its pending migrations")
    return Catalogs(instance.path, labels, on_write, instance.config.get("labels", {}).get("catalog_descriptions"))
