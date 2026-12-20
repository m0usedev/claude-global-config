"""
Notas de Obsidian para los scripts de los sistemas: leer y escribir una nota, trabajar con sus secciones,
nombres de archivo válidos y enlaces entre notas, tanto del mismo vault como de vaults distintos.

No es un comando: lo usan los scripts de los sistemas instalables. Solo usa la librería estándar.
"""

import difflib
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, quote, unquote, urlparse

from _dates import from_iso, from_timestamp
from _frontmatter import Frontmatter, FrontmatterError, join_note, split_note
from _paths import is_within

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
CODE_FENCE = re.compile(r"^\s*(```|~~~)")
# Caracteres que Obsidian no admite en un nombre de nota (o que rompen los enlaces)
INVALID_FILENAME = re.compile(r'[\\/:*?"<>|#^\[\]]')
WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
# Un wikilink entero: embebido (!), nota, título y texto, para convertirlo en un enlace Markdown
WIKILINK_PARTS = re.compile(r"(!?)\[\[([^\]|#]*)(?:#([^\]|]*))?(?:\|([^\]]*))?\]\]")
INLINE_CODE = re.compile(r"`[^`\n]*`")
# Tamaño de una imagen embebida (`![[foto.png|300]]`), que no es su texto
EMBED_SIZE = re.compile(r"^\d+(x\d+)?$")
OBSIDIAN_LINK = re.compile(r"\[[^\]]*\]\((obsidian://[^)]+)\)")
CHECKBOX = re.compile(r"^(\s*)- \[( |x|X)\] (.*)$")
# Caracteres que rompen el destino de un enlace Markdown; el resto (acentos incluidos) queda legible
LINK_TARGET_ESCAPES = {char: f"%{ord(char):02X}" for char in "% ()<>[]"}
# Un enlace Markdown (o un embebido) con su destino: `[texto](destino)` o `![texto](destino)`
MARKDOWN_LINK = re.compile(r"(!?\[[^\]\n]*\]\()([^)\s]+)(\))")
# Destinos que no son un archivo del vault: URLs con esquema (https:, obsidian:, mailto:...) y anclas sueltas
EXTERNAL_TARGET = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.\-]*:|#)")


class NoteError(Exception):
    """Una nota no existe, no se puede leer o no tiene la sección que se busca."""


# --- Nombres y enlaces ----------------------------------------------------------------------

def safe_filename(title: str) -> str:
    """El título como nombre de archivo válido: sin los caracteres que Obsidian no admite y sin espacios repetidos."""
    name = " ".join(INVALID_FILENAME.sub(" ", title).split()).strip(" .")
    if not name:
        raise NoteError(f"'{title}' has no characters that can be used in a file name")
    return name


def vault_of(path: Path, fallback: Path) -> Path:
    """Vault de Obsidian de una ruta: la primera carpeta con .obsidian subiendo, o `fallback` si no está en ninguno."""
    for candidate in (path if path.is_dir() else path.parent, *path.parents):
        if (candidate / ".obsidian").is_dir():
            return candidate
    return fallback


def wikilink(name: str, label: str = "") -> str:
    """`[[nombre]]` o `[[nombre|texto]]`. Es la única forma de enlace que Obsidian reconoce en las propiedades."""
    return f"[[{name}|{label}]]" if label and label != name else f"[[{name}]]"


def link_target(text: str) -> str:
    """Destino de un enlace Markdown: espacios como `%20` y lo que rompería el enlace, también codificado."""
    return "".join(LINK_TARGET_ESCAPES.get(char, char) for char in text)


def relative_target(target: Path, from_note: Path) -> str:
    """Ruta de `target` relativa a la carpeta de `from_note`, codificada como destino de un enlace Markdown."""
    relative = Path(os.path.relpath(target, from_note.parent))
    return "/".join(link_target(part) for part in relative.parts)


def body_link(name: str, label: str = "") -> str:
    """
    Enlace Markdown estándar, para el cuerpo de una nota, a otra nota de su misma carpeta:
    `[texto](Nombre%20de%20nota.md)`. Para una nota de otra carpeta, `note_link`, que calcula la ruta relativa.
    """
    return f"[{label or name}]({link_target(name)}.md)"


def heading_link(heading: str) -> str:
    """Enlace Markdown a un título de la misma nota: `[Título](#Título)`."""
    return f"[{heading}](#{link_target(heading)})"


def note_link(target: Path, from_note: Path, target_vault: Path, from_vault: Path, label: str = "",
              in_property: bool = False) -> str:
    """
    Enlace a una nota desde otra. En el mismo vault, un enlace Markdown estándar con la ruta relativa
    (`[nombre](../Carpeta/Nombre%20de%20nota.md)`), o un wikilink (`[[nombre]]`) con `in_property`, porque en las
    propiedades Obsidian solo reconoce esa forma. Entre vaults distintos, un enlace obsidian:// con el nombre de la
    carpeta del vault y la ruta de la nota dentro de él: en Obsidian, una ruta relativa no sale del vault.
    """
    if target_vault == from_vault:
        if in_property:
            return wikilink(target.stem, label)
        return f"[{label or target.stem}]({relative_target(target, from_note)})"
    relative = target.relative_to(target_vault).with_suffix("")
    url = f"obsidian://open?vault={quote(target_vault.name)}&file={quote(str(relative))}"
    return f"[{label or target.stem}]({url})"


def linked_names(text: str) -> list[str]:
    """Nombres de nota a los que apunta un texto: los de sus wikilinks y los de sus enlaces obsidian://."""
    names = [match.strip() for match in WIKILINK.findall(text)]
    for url in OBSIDIAN_LINK.findall(text):
        file = parse_qs(urlparse(url).query).get("file", [""])[0]
        if file:
            names.append(Path(unquote(file)).name)
    return names


# --- Paso de wikilinks a enlaces Markdown ---------------------------------------------------------

def vault_files(vault: Path) -> dict[str, list[Path]]:
    """Archivos del vault por nombre en minúsculas (`nota.md`, `foto.png`), sin carpetas ocultas. Sirve para resolver
    un wikilink como lo hace Obsidian, que busca por nombre en todo el vault."""
    index: dict[str, list[Path]] = {}
    for path in sorted(vault.rglob("*")):
        if path.is_file() and not any(part.startswith(".") for part in path.relative_to(vault).parts):
            index.setdefault(path.name.lower(), []).append(path)
    return index


def resolve_wikilink(name: str, vault: Path, index: dict[str, list[Path]]) -> Path | None:
    """El archivo al que apunta el nombre de un wikilink (`nota`, `carpeta/nota`, `foto.png`), o None si no existe o
    si hay varios archivos con ese nombre en el vault."""
    for candidate in (vault / name, vault / f"{name}.md"):
        if candidate.is_file():
            return candidate
    file_name = Path(name).name.lower()
    matches = index.get(file_name) or index.get(f"{file_name}.md") or []
    return matches[0] if len(matches) == 1 else None


def wikilinks_to_markdown(text: str, note_path: Path, vault: Path,
                          index: dict[str, list[Path]]) -> tuple[str, list[str]]:
    """
    El texto de una nota con los wikilinks de su cuerpo convertidos en enlaces Markdown estándar con ruta relativa:
    `[[nota]]`, `[[nota#Título|texto]]`, `[[#Título]]` y los embebidos (`![[foto.png]]`). No toca las propiedades,
    donde Obsidian solo reconoce `[[...]]`, ni el código. Devuelve el texto y los wikilinks que no se pudieron
    resolver (nota inexistente o con el nombre repetido en el vault), que se quedan como estaban.
    """
    unresolved: list[str] = []

    def convert(match: re.Match) -> str:
        embed, name, heading, label = match.group(1), match.group(2).strip(), match.group(3), match.group(4)
        anchor = f"#{link_target(heading.strip())}" if heading else ""
        if embed and label and EMBED_SIZE.match(label.strip()):
            label = None
        if not name:
            return f"{embed}[{label or (heading or '').strip()}]({anchor})"
        target = resolve_wikilink(name, vault, index)
        if target is None:
            unresolved.append(match.group(0))
            return match.group(0)
        shown = label or (Path(name).name if target.suffix != ".md" else Path(name).name.removesuffix(".md"))
        return f"{embed}[{shown}]({relative_target(target, note_path)}{anchor})"

    def convert_line(line: str) -> str:
        parts, last = [], 0
        for code in INLINE_CODE.finditer(line):
            parts.append(WIKILINK_PARTS.sub(convert, line[last:code.start()]))
            parts.append(code.group(0))
            last = code.end()
        parts.append(WIKILINK_PARTS.sub(convert, line[last:]))
        return "".join(parts)

    lines = text.split("\n")
    start = 0
    if lines and lines[0].strip() == "---":
        closing = next((index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None)
        start = closing + 1 if closing is not None else 0
    in_code = False
    for position in range(start, len(lines)):
        if CODE_FENCE.match(lines[position]):
            in_code = not in_code
        elif not in_code and "[[" in lines[position]:
            lines[position] = convert_line(lines[position])
    return "\n".join(lines), unresolved


def convert_notes_wikilinks(notes: list[Path], vault: Path,
                            dry_run: bool = False) -> tuple[list[Path], list[tuple[Path, str]]]:
    """
    Convierte los wikilinks del cuerpo de varias notas en enlaces Markdown estándar (ver `wikilinks_to_markdown`).
    Devuelve las notas que cambian y los wikilinks que se quedan sin convertir, con su nota. Con `dry_run` no escribe.
    """
    index = vault_files(vault)
    changed: list[Path] = []
    unresolved: list[tuple[Path, str]] = []
    for note in notes:
        text = note.read_text()
        if "[[" not in text:
            continue
        converted, missing = wikilinks_to_markdown(text, note, vault, index)
        unresolved += [(note, link) for link in missing]
        if converted != text:
            changed.append(note)
            if not dry_run:
                note.write_text(converted)
    return changed, unresolved


# --- Enlaces al mover o renombrar notas ----------------------------------------------------------

def body_lines_outside_code(lines: list[str], start: int):
    """Posiciones de las líneas del cuerpo que no están dentro de un bloque de código, desde `start`."""
    in_code = False
    for position in range(start, len(lines)):
        if CODE_FENCE.match(lines[position]):
            in_code = not in_code
        elif not in_code:
            yield position


def frontmatter_end(lines: list[str]) -> int:
    """Primera línea del cuerpo: la siguiente al `---` que cierra el frontmatter, o 0 si la nota no tiene."""
    if lines and lines[0].strip() == "---":
        closing = next((index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None)
        if closing is not None:
            return closing + 1
    return 0


def outside_inline_code(line: str, change) -> str:
    """Aplica `change` a los trozos de la línea que no son código en línea (`así`)."""
    parts, last = [], 0
    for code in INLINE_CODE.finditer(line):
        parts.append(change(line[last:code.start()]))
        parts.append(code.group(0))
        last = code.end()
    parts.append(change(line[last:]))
    return "".join(parts)


def rewrite_links(text: str, old_note: Path, new_note: Path, moves: dict[Path, Path],
                  shared_names: frozenset = frozenset()) -> str:
    """
    El texto de una nota con sus enlaces Markdown al día después de mover archivos. `moves` va de la ruta antigua a
    la nueva (rutas resueltas). Cambian los enlaces que apuntan a un archivo movido y, si la propia nota se mueve
    (`new_note` distinta de `old_note`), los que con su nueva carpeta apuntarían a otro sitio. Si cambia el nombre de
    una nota, también cambian sus `[[nombre]]`, tanto en las propiedades como en el cuerpo, salvo si otra nota que no
    se mueve se llama igual (`shared_names`, en minúsculas): ese `[[nombre]]` puede ser de la otra (un término del
    catálogo con el nombre de la nota que se renombra para deshacer la ambigüedad). No toca el código.
    """
    renamed = {old.stem: new.stem for old, new in moves.items()
               if old.suffix == ".md" and old.stem != new.stem and old.stem.lower() not in shared_names}

    def fix_markdown(segment: str) -> str:
        def replace(match: re.Match) -> str:
            target = match.group(2)
            if EXTERNAL_TARGET.match(target):
                return match.group(0)
            path_part, hash_mark, anchor = target.partition("#")
            old_target = (old_note.parent / unquote(path_part)).resolve()
            new_target = moves.get(old_target, old_target)
            if new_target == old_target and new_note == old_note:
                return match.group(0)
            return f"{match.group(1)}{relative_target(new_target, new_note)}{hash_mark}{anchor}{match.group(3)}"
        return MARKDOWN_LINK.sub(replace, segment)

    def fix_wikilinks(segment: str) -> str:
        if not renamed or "[[" not in segment:
            return segment

        def replace(match: re.Match) -> str:
            name = match.group(2).strip()
            if name not in renamed:
                return match.group(0)
            return match.group(0).replace(f"[[{match.group(2)}", f"[[{renamed[name]}", 1)
        return WIKILINK_PARTS.sub(replace, segment)

    lines = text.split("\n")
    start = frontmatter_end(lines)
    for position in range(1, max(start - 1, 1)):
        lines[position] = fix_wikilinks(lines[position])
    for position in body_lines_outside_code(lines, start):
        if "](" in lines[position] or "[[" in lines[position]:
            lines[position] = outside_inline_code(lines[position], lambda segment: fix_wikilinks(fix_markdown(segment)))
    return "\n".join(lines)


def move_files(vault: Path, moves: dict[Path, Path], dry_run: bool = False) -> list[Path]:
    """
    Mueve o renombra archivos del vault y deja al día los enlaces de todas sus notas (ver `rewrite_links`).
    Primero reescribe las notas en su sitio y después mueve los archivos. Devuelve las notas cuyo texto cambia,
    con su ruta antigua. Con `dry_run` no escribe ni mueve nada.
    """
    moves = {old.resolve(): new.resolve() for old, new in moves.items()}
    for old, new in moves.items():
        if not old.exists():
            raise NoteError(f"{old} doesn't exist")
        if new.exists() and new != old and not same_file(old, new):
            raise NoteError(f"{new} already exists")
    changed = []
    notes = find_notes(vault)
    # Nombres de notas movidas que también tiene otra nota: su [[nombre]] puede ser de la otra
    moved_names = {old.stem.lower() for old in moves if old.suffix == ".md"}
    shared_names = frozenset(note.stem.lower() for note in notes
                             if note.stem.lower() in moved_names and note.resolve() not in moves)
    for note in notes:
        resolved = note.resolve()
        text = note.read_text()
        updated = rewrite_links(text, resolved, moves.get(resolved, resolved), moves, shared_names)
        if updated != text:
            changed.append(note)
            if not dry_run:
                note.write_text(updated)
    if not dry_run:
        for old, new in moves.items():
            new.parent.mkdir(parents=True, exist_ok=True)
            if same_file(old, new) and old != new:
                # Solo cambian mayúsculas en un disco que no las distingue (Windows, WSL en /mnt/c): en dos pasos
                step = old.with_name(f".{old.name}.renaming")
                old.rename(step)
                step.rename(new)
                if step.exists() and same_file(step, new):  # two names of one file (a hard link): keep the new one
                    step.unlink()
            else:
                old.rename(new)
    return changed


def same_file(first: Path, second: Path) -> bool:
    """Si dos rutas son el mismo archivo (por ejemplo `crm.md` y `CRM.md` en un disco que no distingue mayúsculas)."""
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


# --- Bloques generados ----------------------------------------------------------------------------

def block_markers(name: str) -> tuple[str, str]:
    return f"<!-- {name}:start -->", f"<!-- {name}:end -->"


def read_block(body: str, name: str) -> str | None:
    """Contenido de un bloque generado (entre sus marcadores), o None si la nota no lo tiene."""
    start, end = block_markers(name)
    if start not in body or end not in body:
        return None
    return body.split(start, 1)[1].split(end, 1)[0].strip("\n")


def replace_block(body: str, name: str, content: str) -> str:
    """
    El cuerpo con el bloque generado `name` sustituido por `content`, o añadido al final si no estaba. Lo que hay
    fuera de los marcadores (por ejemplo, la introducción escrita a mano de un índice) no cambia.
    """
    start, end = block_markers(name)
    block = f"{start}\n{content.strip()}\n{end}"
    if start in body and end in body:
        before, rest = body.split(start, 1)
        return before + block + rest.split(end, 1)[1]
    return body.rstrip("\n") + "\n\n" + block + "\n"


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    """Tabla Markdown. Las barras y los saltos de línea de las celdas se escapan para no romperla."""
    def cell(text: str) -> str:
        return str(text).replace("|", "\\|").replace("\n", " ").strip()
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(cell(value) for value in row) + " |" for row in rows]
    return "\n".join(lines)


def table_rows(text: str) -> list[list[str]]:
    """Filas de las tablas Markdown de un texto (sin la cabecera ni la línea de separación), con sus celdas."""
    rows, previous_was_table = [], False
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped.startswith("|"):
            previous_was_table = False
            continue
        if re.match(r"^\|[\s:\-|]+\|$", stripped):
            previous_was_table = True
            continue
        if previous_was_table:
            cells = re.split(r"(?<!\\)\|", stripped.strip("|"))
            rows.append([value.strip().replace("\\|", "|") for value in cells])
        else:
            previous_was_table = False
    return rows


def update_index_note(path: Path, values: dict, title: str, intro: str, block_name: str, block: str,
                      modified_key: str, created_key: str | None, now: str, dry_run: bool = False) -> bool:
    """
    Crea o pone al día una nota índice: las propiedades de `values` (en ese orden) y el bloque generado. La
    introducción escrita a mano y las demás propiedades se conservan; `intro` solo se usa al crear la nota. La fecha
    de `modified_key` (y la de `created_key`, al crear) solo cambia si cambia algo más. Devuelve si cambió.
    """
    if path.exists():
        note = Note.read(path)
        before = path.read_text()
        for key, value in values.items():
            if note.frontmatter.get(key) != value:
                note.frontmatter.set(key, value)
        note.body = replace_block(note.body, block_name, block)
        if join_note(note.frontmatter, note.body) == before:
            return False
        note.frontmatter.set(modified_key, now)
    else:
        frontmatter = Frontmatter.from_dict({**values, **({created_key: now} if created_key else {}), modified_key: now})
        body = f"# {title}\n\n" + (f"{intro.strip()}\n\n" if intro.strip() else "")
        note = Note(path, frontmatter, replace_block(body, block_name, block))
    if not dry_run:
        note.save()
    return True


def obsidian_markdown_links(vault: Path) -> dict | None:
    """
    La configuración de Obsidian del vault (`.obsidian/app.json`) con los enlaces nuevos en Markdown estándar y ruta
    relativa (`useMarkdownLinks` y `newLinkFormat: relative`), para que Obsidian los cree igual que los sistemas.
    None si ya estaba así o si la carpeta no es un vault de Obsidian.
    """
    settings_dir = vault / ".obsidian"
    if not settings_dir.is_dir():
        return None
    try:
        settings = json.loads((settings_dir / "app.json").read_text())
    except (OSError, ValueError):
        settings = {}
    wanted = {"useMarkdownLinks": True, "newLinkFormat": "relative"}
    if all(settings.get(key) == value for key, value in wanted.items()):
        return None
    return {**settings, **wanted}


# --- Notas ------------------------------------------------------------------------------------

class Note:
    """Una nota: sus propiedades y su cuerpo, con utilidades para leer y cambiar sus secciones."""

    def __init__(self, path: Path, frontmatter: Frontmatter, body: str):
        self.path = path
        self.frontmatter = frontmatter
        self.body = body

    @classmethod
    def read(cls, path: Path) -> "Note":
        if not path.is_file():
            raise NoteError(f"{path} doesn't exist")
        frontmatter, body = split_note(path.read_text())
        return cls(path, frontmatter, body)

    @property
    def name(self) -> str:
        return self.path.stem

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(join_note(self.frontmatter, self.body))

    # Secciones: un título y todo lo que hay hasta el siguiente título del mismo nivel o superior

    def _lines(self) -> list[str]:
        return self.body.split("\n")

    def _headings(self) -> list[tuple[int, int, str]]:
        """(línea, nivel, título) de cada título del cuerpo, saltándose los bloques de código."""
        found, in_code = [], False
        for index, line in enumerate(self._lines()):
            if CODE_FENCE.match(line):
                in_code = not in_code
                continue
            match = HEADING.match(line)
            if match and not in_code:
                found.append((index, len(match.group(1)), match.group(2)))
        return found

    def section_range(self, title: str, level: int | None = None, after: str | None = None) -> tuple[int, int]:
        """
        Líneas [inicio, fin) del contenido de la sección (sin su título). `after` limita la búsqueda a lo que hay
        dentro de otra sección, para títulos que se repiten (como `### Hecho` dentro de cada área).
        """
        headings = self._headings()
        lines = self._lines()
        start_bound, end_bound = 0, len(lines)
        if after:
            start_bound, end_bound = self.section_range(after)
        for position, (index, heading_level, heading) in enumerate(headings):
            if not start_bound <= index < end_bound or heading != title or (level and heading_level != level):
                continue
            end = next((other for other, other_level, _ in headings[position + 1:] if other_level <= heading_level), len(lines))
            return index + 1, min(end, end_bound)
        raise NoteError(f"{self.path.name} has no section '{title}'")

    def has_section(self, title: str, level: int | None = None) -> bool:
        return any(heading == title and (level is None or heading_level == level) for _, heading_level, heading in self._headings())

    def section(self, title: str, level: int | None = None, after: str | None = None) -> str:
        start, end = self.section_range(title, level, after)
        return "\n".join(self._lines()[start:end]).strip("\n")

    def replace_section(self, title: str, content: str, level: int | None = None, after: str | None = None) -> None:
        """Sustituye el contenido de una sección. Deja una línea en blanco antes del siguiente título."""
        start, end = self.section_range(title, level, after)
        lines = self._lines()
        new = ["", *content.strip("\n").split("\n"), ""] if content.strip() else [""]
        self.body = "\n".join(lines[:start] + new + lines[end:])

    def append_to_section(self, title: str, new_lines: list[str], level: int | None = None, after: str | None = None) -> None:
        """Añade líneas al final del contenido de una sección, antes de las líneas en blanco que la separan de la siguiente."""
        start, end = self.section_range(title, level, after)
        lines = self._lines()
        content_end = end
        while content_end > start and not lines[content_end - 1].strip():
            content_end -= 1
        # Se conservan las líneas en blanco que había hasta el siguiente título (o se pone una si no había)
        blank_tail = lines[content_end:end] or ([""] if end < len(lines) else [])
        lead = [""] if content_end == start else []
        self.body = "\n".join(lines[:content_end] + lead + new_lines + blank_tail + lines[end:])

    def append_section(self, title: str, level: int, content: str = "", after: str | None = None) -> None:
        """Añade una sección nueva al final del cuerpo, o al final de otra sección si se indica `after`."""
        block = [f"{'#' * level} {title}", *([""] + content.strip("\n").split("\n") if content.strip() else [])]
        if after:
            # Si la sección ya tiene contenido, una línea en blanco separa el título nuevo de lo anterior
            separator = [""] if self.section(after).strip() else []
            self.append_to_section(after, [*separator, *block])
        else:
            self.body = self.body.rstrip("\n") + "\n\n" + "\n".join(block) + "\n"


def checkboxes(text: str) -> list[tuple[bool, str, int]]:
    """Casillas (`- [ ]` / `- [x]`) de un texto: (marcada, texto, sangría)."""
    found = []
    for line in text.split("\n"):
        match = CHECKBOX.match(line)
        if match:
            found.append((match.group(2).lower() == "x", match.group(3).strip(), len(match.group(1))))
    return found


def find_notes(folder: Path, recursive: bool = True) -> list[Path]:
    """Notas Markdown de una carpeta, sin entrar en carpetas ocultas (.obsidian, .git, .claude, .trash)."""
    if not folder.is_dir():
        return []
    pattern = "**/*.md" if recursive else "*.md"
    return sorted(path for path in folder.glob(pattern)
                  if not any(part.startswith(".") for part in path.relative_to(folder).parts))


def within(path: Path, folder: Path) -> bool:
    return is_within(path.resolve(), folder.resolve())


# --- Cambios hechos fuera de los scripts ------------------------------------------------------------

STATE_DIR = Path.home() / ".cache" / "claude-systems"
# Huellas de las versiones revisadas de cada nota, dentro del vault (viaja con su git a todos los equipos)
HASHES_FILE = ".claude/note-hashes.txt"
GIT_TIMEOUT = 10


def git_blob_hash(data: bytes) -> str:
    """La huella de un contenido tal como la calcula git (`git hash-object`): con ella se recupera del historial."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def git_in(folder: Path, *args: str) -> str | None:
    """Salida de un comando git en `folder`, o None si falla (no es un repo, no hay git, el objeto no existe)."""
    try:
        result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def file_date(path: Path) -> str:
    """La fecha de modificación de un archivo en la zona del vault, en el formato de las fechas de las notas."""
    return from_timestamp(path.stat().st_mtime, path)


class ChangeTracker:
    """
    Qué versión de cada nota de un vault está revisada: la que escribió un script o la que se revisó con el usuario.
    Una nota cuyo contenido ya no es esa versión se editó fuera de los scripts (a mano en Obsidian, o desde el agente
    sin pasar por un script) y hay que revisarla. Lo comparten docs, tasks y los catálogos.

    Las huellas de las versiones revisadas están en el vault (`.claude/note-hashes.txt`, una línea `huella ruta` por
    nota), así que viajan con su git: tras un `git pull`, lo que ya se revisó en otro equipo no vuelve a avisar, y un
    cambio de la fecha de un archivo sin cambio de contenido (OneDrive, una copia) tampoco. La huella es la de git, así
    que la versión revisada se recupera del historial para enseñar qué cambió. En este equipo quedan una caché de
    huellas por fecha y tamaño de archivo, para no leer las notas que no han cambiado, y una copia de la última
    versión revisada, por si aún no está en git (en `~/.cache/claude-systems/vault-<hash>`).
    """

    def __init__(self, vault: Path):
        self.vault = vault
        digest = hashlib.sha1(str(vault.resolve()).encode()).hexdigest()[:12]
        self.state_file = STATE_DIR / f"vault-{digest}.json"
        self.hashes_file = vault / HASHES_FILE

    def key(self, path: Path) -> str:
        return path.resolve().relative_to(self.vault.resolve()).as_posix()

    # Huellas revisadas (en el vault)

    def read_reviewed(self) -> dict[str, set[str]]:
        """Las huellas revisadas de cada nota. Puede haber varias por nota tras unir dos equipos (merge=union)."""
        reviewed: dict[str, set[str]] = {}
        try:
            lines = self.hashes_file.read_text().splitlines()
        except OSError:
            return reviewed
        for line in lines:
            digest, _, key = line.partition(" ")
            if len(digest) == 40 and key and all(char in "0123456789abcdef" for char in digest):
                reviewed.setdefault(key, set()).add(digest)
        return reviewed

    def write_reviewed(self, reviewed: dict[str, set[str]]) -> None:
        """Escribe las huellas ordenadas por ruta, sin las de archivos que ya no existen."""
        lines = [f"{digest} {key}" for key in sorted(reviewed) if (self.vault / key).is_file()
                 for digest in sorted(reviewed[key])]
        text = "\n".join(lines) + "\n" if lines else ""
        try:
            if self.hashes_file.read_text() == text:
                return
        except OSError:
            pass
        self.hashes_file.parent.mkdir(parents=True, exist_ok=True)
        self.hashes_file.write_text(text)

    # Caché de este equipo

    def read_cache(self) -> dict:
        try:
            data = json.loads(self.state_file.read_text())
        except (OSError, ValueError):
            return {}
        return {key: value for key, value in data.items() if isinstance(value, list) and len(value) == 3}

    def write_cache(self, cache: dict) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(cache, indent=1, ensure_ascii=False))

    def current_hash(self, path: Path, cache: dict) -> str:
        """La huella del contenido actual; solo lee el archivo si su fecha o su tamaño cambiaron desde la última vez."""
        stat = path.stat()
        key = self.key(path)
        entry = cache.get(key)
        if entry and entry[0] == stat.st_mtime and entry[1] == stat.st_size:
            return entry[2]
        digest = git_blob_hash(path.read_bytes())
        cache[key] = [stat.st_mtime, stat.st_size, digest]
        return digest

    def baseline_path(self, path: Path) -> Path:
        return self.state_file.with_suffix("") / self.key(path)

    def save_baseline(self, path: Path) -> None:
        copy = self.baseline_path(path)
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(path.read_bytes())

    def baseline(self, path: Path) -> str | None:
        """
        El texto de la última versión revisada: del historial de git por su huella o, si no está en git, de la copia
        de este equipo. None si no hay ninguna de las dos.
        """
        for digest in sorted(self.read_reviewed().get(self.key(path), ())):
            text = git_in(self.vault, "cat-file", "-p", digest)
            if text is not None:
                return text
        try:
            return self.baseline_path(path).read_text()
        except OSError:
            return None

    # Lo que usan los scripts

    def record(self, paths: list) -> None:
        """Apunta como revisada la versión actual de los archivos que un script acaba de escribir o revisar."""
        reviewed, cache = self.read_reviewed(), self.read_cache()
        for path in (Path(path) for path in paths if path):
            if path.is_file():
                reviewed[self.key(path)] = {self.current_hash(path, cache)}
                self.save_baseline(path)
        self.write_reviewed(reviewed)
        self.write_cache(cache)

    def classify(self, paths: list[Path]) -> tuple[list[Path], list[Path]]:
        """De `paths`, (los editados después de su versión revisada, los que no tienen ninguna). No escribe nada."""
        reviewed, cache = self.read_reviewed(), self.read_cache()
        changed, unknown = [], []
        for path in paths:
            known = reviewed.get(self.key(path))
            if not known:
                unknown.append(path)
            elif self.current_hash(path, cache) not in known:
                changed.append(path)
        self.write_cache(cache)
        return changed, unknown

    def changed(self, paths: list[Path], accept: bool = False) -> list[Path]:
        """
        De `paths`, los editados después de su versión revisada. Los que no tienen ninguna (anteriores a este
        mecanismo) y, con `accept`, todos, quedan revisados tal como están.
        """
        changed, unknown = self.classify(paths)
        adopted = unknown + (changed if accept else [])
        if adopted:
            self.record(adopted)
        return [] if accept else changed

    def is_recorded(self, path: Path) -> bool:
        """Si el archivo está tal cual su versión revisada."""
        cache = self.read_cache()
        recorded = self.current_hash(path, cache) in self.read_reviewed().get(self.key(path), set())
        self.write_cache(cache)
        return recorded

    def unreviewed(self, paths: list[Path]) -> list[Path]:
        """De `paths`, los que tienen una versión revisada y ya no son ella: un script no debe escribirlos sin revisar."""
        return self.classify([path for path in paths if path.is_file()])[0]

    def edit_date(self, path: Path) -> str:
        """
        Cuándo se hizo la última edición de un archivo, en la zona del vault. Si su versión actual está en git, la
        fecha del commit, salvo que la del archivo sea anterior (se editó aquí y se hizo commit después); si no, la
        del archivo. Tras un `git pull`, la fecha del archivo es la del pull y la del commit es la de la edición.
        """
        stamp = file_date(path)
        key = self.key(path)
        if git_in(self.vault, "status", "--porcelain", "--", key) == "":
            committed = git_in(self.vault, "log", "-1", "--format=%aI", "--", key)
            if committed and committed.strip():
                return min(stamp, from_iso(committed, path))
        return stamp

    def diff(self, path: Path) -> str | None:
        """Qué cambió desde la última versión revisada, como diff unificado; None sin esa versión."""
        before = self.baseline(path)
        if before is None:
            return None
        lines = difflib.unified_diff(before.splitlines(), path.read_text().splitlines(), "before", "now", n=2,
                                     lineterm="")
        return "\n".join(list(lines)[2:])


# --- Notas que edita el agente (hooks PostToolUse y Stop) ----------------------------------------------

def pending_edits_file(system_id: str, session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "unknown")
    return STATE_DIR / f"{system_id}-pending-{safe}.txt"


def hook_session(hook_data: dict) -> str:
    """El id de sesión del evento de un hook, con el nombre de campo de Claude Code o el de Copilot CLI."""
    return str(hook_data.get("session_id") or hook_data.get("sessionId") or "")


def hook_file_path(hook_data: dict) -> str | None:
    """
    El archivo que editó la herramienta de un evento PostToolUse. Acepta los formatos de Claude Code (`tool_input`
    con `file_path`) y de Copilot CLI (`toolArgs`, a veces como texto JSON, con `path` o `filePath`).
    """
    tool_input = hook_data.get("tool_input", hook_data.get("toolArgs")) or {}
    if isinstance(tool_input, str):
        try:
            tool_input = json.loads(tool_input)
        except json.JSONDecodeError:
            return None
    if not isinstance(tool_input, dict):
        return None
    value = next((tool_input[key] for key in ("file_path", "path", "filePath") if tool_input.get(key)), None)
    return value if isinstance(value, str) else None


def remember_edit(system_id: str, hook_data: dict, wanted: Callable[[Path], bool]) -> None:
    """PostToolUse (Edit/Write): apunta la nota que editó el agente si es de este sistema, para revisarla al acabar."""
    file_path = hook_file_path(hook_data)
    if not file_path or not file_path.endswith(".md"):
        return
    path = Path(file_path).expanduser().resolve()
    if wanted(path):
        pending = pending_edits_file(system_id, hook_session(hook_data))
        pending.parent.mkdir(parents=True, exist_ok=True)
        with pending.open("a") as handle:
            handle.write(str(path) + "\n")


def take_edits(system_id: str, hook_data: dict) -> list[Path]:
    """Stop: las notas que editó el agente durante el turno (sin repetir y que aún existen), y olvida la lista."""
    pending = pending_edits_file(system_id, hook_session(hook_data))
    if not pending.exists():
        return []
    paths = list(dict.fromkeys(line.strip() for line in pending.read_text().splitlines() if line.strip()))
    pending.unlink()
    return [Path(raw) for raw in paths if Path(raw).is_file()]


def changed_parts(before: str | None, now_text: str, ignored: set[str], metadata_only: bool = False) -> tuple[bool, bool]:
    """
    (cambió el cuerpo, cambiaron los metadatos) entre dos versiones de una nota, sin contar las propiedades de
    `ignored` (las fechas). Sin versión anterior, cuenta como cambiado el cuerpo, o solo los metadatos con
    `metadata_only`.
    """
    if before is None:
        return not metadata_only, metadata_only
    frontmatter, body = split_note(now_text)
    try:
        old_frontmatter, old_body = split_note(before)
    except (FrontmatterError, ValueError):
        old_frontmatter, old_body = Frontmatter(), ""
    meta = {k: v for k, v in frontmatter.to_dict().items() if k not in ignored}
    old_meta = {k: v for k, v in old_frontmatter.to_dict().items() if k not in ignored}
    return old_body.strip() != body.strip(), meta != old_meta


# --- Tipos de propiedad de Obsidian ----------------------------------------------------------------

def merge_property_types(vault: Path, wanted: dict[str, str]) -> bool:
    """
    Añade a `.obsidian/types.json` los tipos de propiedad que faltan. Los que ya existen no cambian, salvo `date`
    cuando se pide `datetime`: varios sistemas comparten nombres de campo (creada) y datetime admite también fechas
    sin hora. No hace nada si el vault no tiene `.obsidian/`. Devuelve si cambió algo.
    """
    obsidian = vault / ".obsidian"
    if not obsidian.is_dir():
        return False
    path = obsidian / "types.json"
    try:
        data = json.loads(path.read_text()) if path.exists() else {"types": {}}
    except ValueError:
        return False
    types = data.setdefault("types", {})
    changes = {key: kind for key, kind in wanted.items()
               if key not in types or (types[key] == "date" and kind == "datetime")}
    if not changes:
        return False
    types.update(changes)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return True
