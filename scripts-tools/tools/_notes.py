"""
Notas de Obsidian para los scripts de los sistemas: leer y escribir una nota, trabajar con sus secciones,
nombres de archivo válidos y enlaces entre notas, tanto del mismo vault como de vaults distintos.

No es un comando: lo usan los scripts de los sistemas instalables. Solo usa la librería estándar.
"""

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
OBSIDIAN_LINK = re.compile(r"\[[^\]]*\]\((obsidian://[^)]+)\)")
CHECKBOX = re.compile(r"^(\s*)- \[( |x|X)\] (.*)$")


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


def note_link(target: Path, from_note: Path, target_vault: Path, from_vault: Path, label: str = "") -> str:
    """
    Enlace a una nota desde otra. En el mismo vault es un wikilink (`[[nombre]]`), que Obsidian mantiene al renombrar.
    Entre vaults distintos, un enlace obsidian:// con el nombre de la carpeta del vault y la ruta de la nota dentro de él.
    """
    if target_vault == from_vault:
        return f"[[{target.stem}|{label}]]" if label and label != target.stem else f"[[{target.stem}]]"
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
