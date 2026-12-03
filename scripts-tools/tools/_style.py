"""
Estilos de terminal compartidos por los comandos de scripts-tools: colores, símbolos de estado, títulos y tablas alineadas.

No es un comando: install.py, copilot_tools y check_copilot_config se saltan los archivos que empiezan por `_`.
Solo usa la librería estándar, así que también lo pueden usar los scripts que tienen que funcionar sin el venv.
Los colores se apagan solos cuando la salida no va a una terminal (tuberías, --json, hooks) o si está definido
NO_COLOR; FORCE_COLOR los enciende igualmente.
"""

import os
import re
import shutil
import sys
import unicodedata

CODES = {
    "bold": "1", "dim": "2", "italic": "3",
    "red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36", "gray": "90",
}
# Símbolos de un solo ancho: los emojis ocupan una o dos columnas según la terminal y descuadran la alineación
STATUS = {
    "ok": ("✔", "green"),
    "missing": ("✘", "red"),
    "outdated": ("↓", "yellow"),
    "warning": ("▲", "yellow"),
    "info": ("•", "blue"),
}
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def color_enabled(stream=sys.stdout) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return stream.isatty() and os.environ.get("TERM") != "dumb"


def paint(text: str, *styles: str, stream=sys.stdout) -> str:
    """Envuelve `text` en los códigos ANSI de `styles` (por ejemplo "bold", "green"), o lo devuelve tal cual si no hay color."""
    if not styles or not color_enabled(stream):
        return text
    codes = ";".join(CODES[style] for style in styles)
    return f"\x1b[{codes}m{text}\x1b[0m"


def visible_width(text: str) -> int:
    """Columnas que ocupa el texto en pantalla: ignora los códigos ANSI y cuenta como dos los caracteres anchos (CJK, emoji)."""
    plain = ANSI.sub("", text)
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 0 if unicodedata.combining(char) else 1 for char in plain)


def pad(text: str, width: int) -> str:
    return text + " " * max(0, width - visible_width(text))


def screen_width() -> int | None:
    """Columnas de la terminal, o None si la salida no va a una terminal (entonces las líneas nunca se parten)."""
    return shutil.get_terminal_size((120, 20)).columns if color_enabled() else None


# Una palabra con los códigos de color solo alrededor, por ejemplo `\x1b[2m/a/long/path\x1b[0m`
WRAPPED_WORD = re.compile(r"^((?:\x1b\[[0-9;]*m)*)([^\x1b]*)((?:\x1b\[[0-9;]*m)*)$")


def pack_segments(plain: str, width: int) -> list[str]:
    """Parte texto sin color en trozos de como mucho `width`, mejor después de una `/` para que las rutas se lean bien."""
    pieces, current = [], ""
    for segment in re.split(r"(?<=/)", plain):
        if visible_width(current + segment) <= width:
            current += segment
            continue
        if visible_width(segment) <= width:
            pieces.append(current)
            current = segment
            continue
        # Un segmento más largo que una línea entera: se llena la línea actual y se sigue cortando
        while visible_width(current + segment) > width:
            room = width - visible_width(current)
            pieces.append(current + segment[:room])
            current, segment = "", segment[room:]
        current = segment
    return [*pieces, current] if current else pieces


def split_long_word(word: str, width: int) -> list[str]:
    """
    Parte a la fuerza una palabra más ancha que `width` (por ejemplo una ruta larga). Si la palabra tiene color,
    cada trozo lo conserva. Las palabras con códigos de color en medio se dejan enteras.
    """
    match = WRAPPED_WORD.match(word)
    if visible_width(word) <= width or not match:
        return [word]
    opening, plain, closing = match.groups()
    pieces = pack_segments(plain, width)
    reset = "\x1b[0m" if opening else ""
    return [f"{opening}{piece}{reset}" for piece in pieces[:-1]] + [f"{opening}{pieces[-1]}{closing}"]


def wrap(text: str, width: int | None) -> list[str]:
    """
    Parte `text` en líneas de como mucho `width` columnas visibles, cortando por los espacios. No se pierde nada.
    Tiene en cuenta los códigos ANSI: un estilo que sigue abierto en un salto de línea se cierra al final de la
    línea y se vuelve a abrir en la siguiente, así que cada línea se pinta bien por sí sola. `width=None` no parte.
    """
    if width is None or visible_width(text) <= width:
        return [text]
    words = [piece for word in text.split(" ") for piece in split_long_word(word, max(1, width))]
    lines, current, active = [], "", ""
    for word in words:
        candidate = f"{current} {word}" if current else word
        if current and visible_width(candidate) > width:
            lines.append(current + ("\x1b[0m" if active else ""))
            current = active + word
        else:
            current = candidate
        # Guarda el estilo que queda abierto tras esta palabra: el último código, salvo que sea un reset
        for code in ANSI.findall(word):
            active = "" if code in ("\x1b[0m", "\x1b[m") else code
    lines.append(current)
    return lines


def hanging(prefix: str, text: str) -> str:
    """`prefix` + `text`, partido al ancho de la terminal con las líneas siguientes alineadas bajo el texto."""
    indent = visible_width(prefix)
    screen = screen_width()
    lines = wrap(text, max(20, screen - indent) if screen else None)
    return prefix + ("\n" + " " * indent).join(lines)


# --- Piezas de la salida ---------------------------------------------------------

def title(text: str) -> str:
    """Título principal de la salida de un comando."""
    return "\n" + paint(f" {text} ", "bold", "cyan") + "\n" + paint("─" * (visible_width(text) + 2), "cyan")


def section(text: str) -> str:
    """Título de un grupo de líneas."""
    return "\n" + paint(text, "bold", "blue")


def symbol(status: str) -> str:
    """Símbolo de estado con color: ok, missing, outdated, warning o info."""
    char, color = STATUS[status]
    return paint(char, color, "bold")


def hint(text: str, indent: int = 0) -> str:
    """Línea secundaria bajo un elemento, como la forma de arreglarlo. Si es larga, sigue alineada después de la flecha."""
    return hanging(" " * indent + paint("  → ", "dim"), paint(text, "dim"))


def label(name: str, value: str) -> str:
    """Línea `Nombre: valor` con el nombre atenuado."""
    return f"  {paint(name + ':', 'dim')} {value}"


def muted(text: str) -> str:
    return paint(text, "dim")


def success(text: str) -> str:
    return paint(f"✔ {text}", "green")


def error(text: str) -> str:
    return paint(f"✘ {text}", "red", "bold", stream=sys.stderr)


def table(rows: list[list[str]], indent: int = 2, gap: int = 2) -> str:
    """
    Filas alineadas en columnas. Las celdas pueden venir ya pintadas: los anchos ignoran los códigos ANSI.
    En una terminal, si la última columna no cabe, sigue en las líneas siguientes alineada bajo su columna.
    """
    if not rows:
        return ""
    columns = max(len(row) for row in rows)
    widths = [max(visible_width(row[index]) for row in rows if index < len(row)) for index in range(columns - 1)]
    screen = screen_width()
    lines = []
    for row in rows:
        cells = [pad(cell, widths[index]) for index, cell in enumerate(row[:-1])]
        prefix = " " * indent + "".join(cell + " " * gap for cell in cells)
        lines.append(hanging(prefix, row[-1]).rstrip())
    return "\n".join(lines)
