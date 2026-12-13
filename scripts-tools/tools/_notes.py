"""
Notas de Obsidian para los scripts de los sistemas: leer y escribir una nota, trabajar con sus secciones,
nombres de archivo válidos y enlaces entre notas, tanto del mismo vault como de vaults distintos.

No es un comando: lo usan los scripts de los sistemas instalables. Solo usa la librería estándar.
"""

import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from _frontmatter import Frontmatter, join_note, split_note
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
