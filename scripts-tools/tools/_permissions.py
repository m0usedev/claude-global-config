"""
Permisos allow / ask / deny para Copilot CLI, con la misma sintaxis que los de Claude Code.

Copilot CLI no lee reglas de permisos del settings.json del usuario: solo admite flags en cada ejecución
(--allow-tool, --deny-tool, --add-dir) y las reglas de la organización. Por eso las reglas viven en dos archivos
con la forma `{"permissions": {"allow": [], "ask": [], "deny": [], "additionalDirectories": [], "defaultMode": ""}}`:
- ~/.copilot/permissions.json: comunes a todos los equipos (versionado).
- ~/.copilot/settings.machine.json: solo de este equipo (no versionado).

Se aplican de dos formas:
- launch_args(): traduce lo que se puede a flags de Copilot. Lo usan el alias `copilot` (internal/launch.py)
  y copilot_setup.
- decide(): lo que se evalúa en el hook PreToolUse (internal/permissions.py guard). Las reglas deny y ask se
  cumplen siempre ahí, aunque no tengan traducción a flags (por ejemplo `Bash(rm -rf *)` o `Bash(git -C * push*)`).

Reglas: `Bash(<comando con *>)`, `Read(<ruta>)` y `Edit(<ruta>)`. Las rutas siguen el formato de Claude Code:
`~/x` en el home, `//x` absoluta, `/x` relativa a ~/.copilot, `./x` relativa a la carpeta de trabajo, y sin barra
inicial (`.env`, `**/.env`, `secrets/**`) en cualquier carpeta.

No es un comando: lo usan internal/permissions.py, internal/launch.py y copilot_setup. Solo usa la librería estándar.
"""

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

COPILOT_DIR = Path.home() / ".copilot"
SHARED_FILE = COPILOT_DIR / "permissions.json"
MACHINE_FILE = COPILOT_DIR / "settings.machine.json"
ENABLED_DIR = COPILOT_DIR / "systems-enabled"
LEVELS = ("deny", "ask", "allow")
RULE = re.compile(r"^(\w+)\((.*)\)$")
COMMAND_SEPARATORS = re.compile(r"&&|\|\||;|\||\n")

# Nombres de las herramientas en Copilot y en Claude Code (en minúsculas)
SHELL_TOOLS = {"bash", "shell", "powershell"}
READ_TOOLS = {"read", "view", "grep", "glob", "notebookread"}
EDIT_TOOLS = {"edit", "multiedit", "write", "create", "notebookedit", "str_replace_editor", "str_replace",
              "insert", "apply_patch"}
PATH_KEYS = ("file_path", "path", "notebook_path", "filePath")


class PermissionsError(Exception):
    """Un archivo de permisos no se puede leer o no es un JSON válido."""


@dataclass
class Rules:
    """Las reglas de los dos archivos juntas, en el orden en que se leen."""
    allow: list[str] = field(default_factory=list)
    ask: list[str] = field(default_factory=list)
    deny: list[str] = field(default_factory=list)
    additional_directories: list[str] = field(default_factory=list)
    default_mode: str = ""

    def level(self, name: str) -> list[str]:
        return getattr(self, name)


def read_permissions(path: Path) -> dict:
    """El bloque `permissions` de un archivo. Si el archivo no existe, está vacío."""
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text()).get("permissions", {})
    except json.JSONDecodeError as error:
        raise PermissionsError(f"{path} is not valid JSON: {error}") from error


def load_rules(files: tuple[Path, ...] = (SHARED_FILE, MACHINE_FILE)) -> Rules:
    rules = Rules()
    for path in files:
        permissions = read_permissions(path)
        for level in LEVELS:
            rules.level(level).extend(permissions.get(level, []))
        rules.additional_directories.extend(permissions.get("additionalDirectories", []))
        rules.default_mode = permissions.get("defaultMode", rules.default_mode)
    return rules


def parse_rule(rule: str) -> tuple[str, str] | None:
    """`Bash(git push *)` -> ("Bash", "git push *"). None si la regla no tiene esa forma."""
    match = RULE.match(rule.strip())
    return (match.group(1), match.group(2)) if match else None


# --- Comandos de shell ------------------------------------------------------------------

def command_segments(command: str) -> list[str]:
    """Los comandos de una línea compuesta (`a && b | c`), cada uno sin espacios sobrantes."""
    return [" ".join(part.split()) for part in COMMAND_SEPARATORS.split(command) if part.strip()]


def command_matches(pattern: str, command: str) -> bool:
    """`*` vale cualquier texto. El patrón tiene que cubrir el comando entero, como en Claude Code."""
    regex = ".*".join(re.escape(" ".join(piece.split())) for piece in pattern.split("*"))
    # Un espacio antes de `*` también deja pasar el comando sin argumentos: `git push *` cubre `git push`
    return re.fullmatch(regex, command) is not None or (
        pattern.rstrip().endswith(" *") and command == " ".join(pattern.rstrip()[:-1].split()))


# --- Rutas ------------------------------------------------------------------------------

def glob_to_regex(pattern: str) -> str:
    """Glob de rutas a regex: `**/` cualquier número de carpetas, `**` cualquier cosa, `*` y `?` dentro de un nombre."""
    regex, index = "", 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            regex, index = regex + "(?:.*/)?", index + 3
        elif pattern.startswith("**", index):
            regex, index = regex + ".*", index + 2
        elif pattern[index] == "*":
            regex, index = regex + "[^/]*", index + 1
        elif pattern[index] == "?":
            regex, index = regex + "[^/]", index + 1
        else:
            regex, index = regex + re.escape(pattern[index]), index + 1
    return regex


def absolute_pattern(pattern: str, cwd: str) -> str:
    """El patrón de una regla de ruta como glob absoluto (ver los formatos en la docstring del módulo)."""
    if pattern.startswith("//"):
        return pattern[1:]
    if pattern == "~" or pattern.startswith("~/"):
        return str(Path.home()) + pattern[1:]
    if pattern.startswith("/"):
        return str(COPILOT_DIR) + pattern
    if pattern.startswith("./"):
        return os.path.join(cwd, pattern[2:])
    return "/**/" + pattern


def path_matches(pattern: str, path: str, cwd: str) -> bool:
    regex = glob_to_regex(absolute_pattern(pattern, cwd))
    return re.fullmatch(regex, path) is not None or re.fullmatch(regex, path + "/") is not None


def resolve_target(raw_path: str, cwd: str) -> str:
    expanded = os.path.expanduser(raw_path)
    return os.path.realpath(expanded if os.path.isabs(expanded) else os.path.join(cwd, expanded))


# --- Decisión del hook --------------------------------------------------------------------

def tool_kind(tool_name: str) -> str | None:
    """shell, read o edit según el nombre de la herramienta; None para las demás."""
    name = tool_name.lower()
    if name in SHELL_TOOLS:
        return "shell"
    if name in READ_TOOLS:
        return "read"
    if name in EDIT_TOOLS:
        return "edit"
    return None


def rule_applies(rule: str, kind: str, value: str, cwd: str) -> bool:
    """Si la regla es del tipo de la herramienta y cubre el comando o la ruta."""
    parsed = parse_rule(rule)
    if parsed is None:
        return False
    rule_tool, pattern = parsed
    if kind == "shell" and rule_tool == "Bash":
        return any(command_matches(pattern, segment) for segment in command_segments(value))
    if (kind, rule_tool) in (("read", "Read"), ("edit", "Edit")):
        return path_matches(pattern, value, cwd)
    return False


def decide(rules: Rules, tool_name: str, tool_input: dict, cwd: str) -> tuple[str, str] | None:
    """
    ("deny" | "ask", motivo) si una regla deny o ask cubre la llamada; None si no hay ninguna (Copilot decide).
    deny gana a ask. Las reglas allow no se evalúan aquí: van a Copilot como --allow-tool.
    """
    kind = tool_kind(tool_name)
    if kind is None:
        return None
    if kind == "shell":
        value = str(tool_input.get("command") or "")
    else:
        raw_path = next((str(tool_input[key]) for key in PATH_KEYS if tool_input.get(key)), "")
        value = resolve_target(raw_path, cwd) if raw_path else ""
    if not value:
        return None
    for level in ("deny", "ask"):
        rule = next((rule for rule in rules.level(level) if rule_applies(rule, kind, value, cwd)), None)
        if rule:
            return level, f"matches the {level} rule {rule} of ~/.copilot/permissions.json or settings.machine.json"
    return None


# --- Flags de Copilot -------------------------------------------------------------------

def shell_flag(pattern: str) -> str | None:
    """
    `Bash(...)` a la sintaxis de Copilot, que solo distingue el comando y su primer subcomando:
    `git status*` -> `shell(git status)`, `python3 *` -> `shell(python3)`. None si no se puede traducir sin
    cambiar su alcance (opciones como `-a`, comodines en medio o más de dos palabras); el hook cubre esas.
    """
    words = pattern.rstrip(" *").split()
    if not words or len(words) > 2 or "*" in " ".join(words) or any(word.startswith("-") for word in words):
        return None
    return f"shell({' '.join(words)})"


def path_flag(kind: str, pattern: str) -> str:
    """`Read(...)`/`Edit(...)` a `read(...)`/`write(...)`. `//x` pasa a `/x` y `./x` a `x`."""
    if pattern.startswith("//"):
        pattern = pattern[1:]
    elif pattern.startswith("./"):
        pattern = pattern[2:]
    elif pattern.startswith("/"):
        pattern = str(COPILOT_DIR) + pattern
    return f"{kind}({pattern})"


def tool_flag(rule: str) -> str | None:
    parsed = parse_rule(rule)
    if parsed is None:
        return None
    rule_tool, pattern = parsed
    if rule_tool == "Bash":
        return shell_flag(pattern)
    if rule_tool == "Read":
        return path_flag("read", pattern)
    if rule_tool == "Edit":
        return path_flag("write", pattern)
    return None


def plugin_dirs() -> list[Path]:
    """Los plugins de los sistemas activos: un symlink por sistema en systems-enabled/."""
    if not ENABLED_DIR.is_dir():
        return []
    return [link for link in sorted(ENABLED_DIR.iterdir()) if link.is_dir()]


def plugin_args() -> list[str]:
    """Copilot carga un plugin por cada --plugin-dir: no acepta una carpeta que contenga varios."""
    return [f"--plugin-dir={path.resolve()}" for path in plugin_dirs()]


def launch_args(rules: Rules | None = None) -> list[str]:
    """Flags para arrancar Copilot con los plugins de los sistemas, los directorios extra y las reglas traducibles."""
    rules = rules or load_rules()
    args = plugin_args()
    for directory in dict.fromkeys(rules.additional_directories):
        if directory == "/":
            args.append("--allow-all-paths")
        else:
            args.append(f"--add-dir={os.path.realpath(os.path.expanduser(directory))}")
    if rules.default_mode == "acceptEdits":
        args.append("--allow-tool=write")
    for level, flag in (("allow", "--allow-tool"), ("deny", "--deny-tool")):
        translated = (tool_flag(rule) for rule in rules.level(level))
        args += [f"{flag}={value}" for value in dict.fromkeys(value for value in translated if value)]
    return args
