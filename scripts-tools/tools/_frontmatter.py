"""
Frontmatter de las notas de Obsidian: lee y escribe el subconjunto de YAML que usa Obsidian en sus propiedades.

Entiende escalares (texto, números y fechas como texto, booleanos, vacío), listas en bloque (`  - valor`) e inline
(`[a, b]`), y cadenas entre comillas como "[[enlace]]". Lo que no entiende (mapas anidados, texto multilínea)
lo conserva tal cual, línea a línea. Al escribir solo vuelve a generar las claves que han cambiado, así una nota
editada en Obsidian no cambia de formato por pasar por un script.

No es un comando: lo usan los scripts de los sistemas instalables. Solo usa la librería estándar.
"""

import re
from dataclasses import dataclass, field

FENCE = "---"
# Una clave al principio de la línea: `clave:` o `clave: valor`
KEY_LINE = re.compile(r"^([^\s#\-][^:]*?):(?:[ \t]+(.*))?$")
LIST_ITEM = re.compile(r"^\s*-(?:\s+(.*))?$")
DATE_LIKE = re.compile(r"^\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?$")
# Caracteres que, al principio de un valor, YAML interpreta de otra forma
SPECIAL_START = tuple("[]{}\"'#&*!|>%@`,?:-")
RESERVED_WORDS = {"true", "false", "yes", "no", "null", "~", "on", "off"}

Value = str | bool | list | None


class FrontmatterError(Exception):
    """El frontmatter de una nota no tiene un formato que se pueda leer."""


@dataclass
class Entry:
    """Una clave del frontmatter: su valor si se entiende, y sus líneas originales para conservarla si no se toca."""
    key: str
    value: Value
    raw: list[str] = field(default_factory=list)
    known: bool = True
    dirty: bool = False


# --- Leer ------------------------------------------------------------------------------

def parse_scalar(text: str) -> Value:
    """Un valor suelto: quita las comillas y reconoce booleanos y vacío. El resto (números, fechas) queda como texto."""
    text = text.strip()
    if text == "" or text in ("null", "~"):
        return None
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if len(text) >= 2 and text[0] == text[-1] == "'":
        return text[1:-1].replace("''", "'")
    if text in ("true", "false"):
        return text == "true"
    return text


def split_inline_list(text: str) -> list[str]:
    """Los elementos de `[a, "b, c", d]`, respetando las comas dentro de comillas."""
    items, current, quote = [], "", ""
    for char in text:
        if quote:
            current += char
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
            current += char
        elif char == ",":
            items.append(current)
            current = ""
        else:
            current += char
    if current.strip():
        items.append(current)
    return [item.strip() for item in items]


def parse_entry(key: str, inline: str, continuation: list[str]) -> tuple[Value, bool]:
    """Valor de una clave a partir de su texto en la misma línea y de las líneas siguientes. Devuelve (valor, entendido)."""
    inline = inline.strip()
    meaningful = [line for line in continuation if line.strip()]
    if not inline and not meaningful:
        return None, True
    if not inline and all(LIST_ITEM.match(line) for line in meaningful):
        values = [parse_scalar(LIST_ITEM.match(line).group(1) or "") for line in meaningful]
        return [value for value in values if value is not None], True
    if inline.startswith("[") and inline.endswith("]") and not inline.startswith("[[") and not meaningful:
        values = [parse_scalar(item) for item in split_inline_list(inline[1:-1])]
        return [value for value in values if value is not None], True
    if inline and not meaningful and not inline.startswith(("|", ">", "{")):
        return parse_scalar(inline), True
    return None, False


def parse(lines: list[str]) -> list[Entry]:
    """Las claves del frontmatter (sin las líneas `---`), en orden. Las líneas antes de la primera clave se descartan."""
    entries: list[Entry] = []
    current: tuple[str, str, list[str]] | None = None

    def close() -> None:
        if current:
            key, inline, rest = current
            value, known = parse_entry(key, inline, rest[1:])
            entries.append(Entry(key, value, rest, known))

    for line in lines:
        match = KEY_LINE.match(line)
        if match and not line.startswith((" ", "\t")):
            close()
            current = (match.group(1).strip(), match.group(2) or "", [line])
        elif current:
            current[2].append(line)
    close()
    return entries


# --- Escribir ----------------------------------------------------------------------------

def needs_quotes(text: str) -> bool:
    """Si un texto tiene que ir entre comillas para que YAML lo lea como el mismo texto."""
    if text == "" or text != text.strip() or text.lower() in RESERVED_WORDS:
        return True
    if text.startswith(SPECIAL_START) or ": " in text or " #" in text or text.endswith(":"):
        return True
    return False


def format_scalar(value: Value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value)
    if DATE_LIKE.match(text) or not needs_quotes(text):
        return text
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def format_entry(key: str, value: Value) -> list[str]:
    """Líneas de una clave con el formato que usa Obsidian: listas en bloque con dos espacios."""
    if isinstance(value, list):
        if not value:
            return [f"{key}: []"]
        return [f"{key}:"] + [f"  - {format_scalar(item)}" for item in value]
    scalar = format_scalar(value)
    return [f"{key}: {scalar}" if scalar else f"{key}:"]


# --- Frontmatter de una nota ------------------------------------------------------------------

class Frontmatter:
    """Las propiedades de una nota. Las claves que no se tocan se escriben igual que estaban."""

    def __init__(self, entries: list[Entry] | None = None):
        self._entries: list[Entry] = entries or []

    @classmethod
    def from_lines(cls, lines: list[str]) -> "Frontmatter":
        return cls(parse(lines))

    @classmethod
    def from_dict(cls, values: dict) -> "Frontmatter":
        """Frontmatter nuevo con las claves en el orden del diccionario."""
        frontmatter = cls()
        for key, value in values.items():
            frontmatter.set(key, value)
        return frontmatter

    def _find(self, key: str) -> Entry | None:
        return next((entry for entry in self._entries if entry.key == key), None)

    def keys(self) -> list[str]:
        return [entry.key for entry in self._entries]

    def get(self, key: str, default: Value = None) -> Value:
        """Valor de una clave. Las que no se entienden devuelven su texto original sin la clave."""
        entry = self._find(key)
        if entry is None:
            return default
        if not entry.known:
            return "\n".join(entry.raw)
        return entry.value if entry.value is not None else default

    def get_list(self, key: str) -> list:
        """Valor de una clave como lista: vacía si no está, y de un elemento si es un valor suelto."""
        value = self.get(key)
        if value is None or value == "":
            return []
        return value if isinstance(value, list) else [value]

    def set(self, key: str, value: Value) -> None:
        entry = self._find(key)
        if entry is None:
            self._entries.append(Entry(key, value, known=True, dirty=True))
        else:
            entry.value, entry.known, entry.dirty = value, True, True

    def remove(self, key: str) -> None:
        self._entries = [entry for entry in self._entries if entry.key != key]

    def to_dict(self) -> dict:
        return {entry.key: self.get(entry.key) for entry in self._entries}

    def to_lines(self) -> list[str]:
        lines = []
        for entry in self._entries:
            lines += format_entry(entry.key, entry.value) if entry.dirty or not entry.raw else entry.raw
        return lines


def split_note(text: str) -> tuple[Frontmatter, str]:
    """Separa el frontmatter (entre las dos primeras líneas `---`) del cuerpo de la nota."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != FENCE:
        return Frontmatter(), text
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == FENCE:
            body = "\n".join(lines[index + 1:])
            return Frontmatter.from_lines(lines[1:index]), body
    raise FrontmatterError("the frontmatter is not closed with ---")


def join_note(frontmatter: Frontmatter, body: str) -> str:
    """Texto completo de la nota. Sin propiedades, no escribe el bloque `---`."""
    lines = frontmatter.to_lines()
    if not lines:
        return body
    return "\n".join([FENCE, *lines, FENCE]) + "\n" + body.lstrip("\n")
