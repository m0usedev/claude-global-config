"""
Entrada y salida de los hooks de Copilot CLI: leer el evento, añadir contexto y decidir sobre una herramienta.

Copilot CLI acepta los hooks con los nombres de evento de Claude Code (SessionStart, UserPromptSubmit, PreToolUse)
y les pasa los campos con los nombres de Claude (session_id, tool_name, tool_input). Con sus propios nombres
(sessionStart, preToolUse) usa camelCase (sessionId, toolName, toolArgs). Este módulo acepta los dos formatos,
así un cambio en Copilot no rompe los hooks.

El contexto se añade en UserPromptSubmit, el evento que la ayuda de Copilot documenta para `additionalContext`,
y solo la primera vez de cada sesión: un archivo marca en hook-state/ que ya se dio.

No es un comando: lo usan los scripts de internal/. Solo usa la librería estándar, porque lo usan los hooks.
"""

import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

COPILOT_DIR = Path.home() / ".copilot"
STATE_DIR = COPILOT_DIR / "hook-state"
STATE_MAX_AGE_SECONDS = 7 * 24 * 3600


@dataclass
class HookEvent:
    """El evento de un hook con los campos que usan los scripts, venga en el formato de Claude o en el de Copilot."""
    session_id: str = ""
    cwd: str = ""
    tool_name: str = ""
    tool_input: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)


def parse_event(text: str) -> HookEvent:
    """Convierte el JSON del evento en un HookEvent. Un texto vacío o no válido da un evento vacío."""
    try:
        data = json.loads(text or "{}")
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    tool_input = data.get("tool_input", data.get("toolArgs", {}))
    if isinstance(tool_input, str):
        # Copilot puede mandar los argumentos como texto JSON
        try:
            tool_input = json.loads(tool_input)
        except json.JSONDecodeError:
            tool_input = {"command": tool_input}
    return HookEvent(
        session_id=str(data.get("session_id") or data.get("sessionId") or ""),
        cwd=str(data.get("cwd") or ""),
        tool_name=str(data.get("tool_name") or data.get("toolName") or ""),
        tool_input=tool_input if isinstance(tool_input, dict) else {},
        raw=data,
    )


def read_event() -> HookEvent:
    """Lee el evento de stdin. Si no hay stdin (se ejecuta a mano en una terminal), devuelve un evento vacío."""
    if sys.stdin is None or sys.stdin.isatty():
        return HookEvent()
    return parse_event(sys.stdin.read())


def event_cwd(event: HookEvent) -> str:
    """Carpeta de trabajo de la sesión: la del evento o, si no la trae, la del proceso."""
    return event.cwd or os.getcwd()


# --- Salida -------------------------------------------------------------------------

def emit_decision(decision: str, reason: str, event_name: str = "PreToolUse") -> None:
    """
    Decisión sobre una herramienta (deny o ask). Se imprime en el formato de Copilot (claves en la raíz) y en el de
    Claude Code (hookSpecificOutput), porque Copilot lee el de Claude en los eventos con nombre de Claude.
    """
    print(json.dumps({
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
        "hookSpecificOutput": {
            "hookEventName": event_name,
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        },
    }, ensure_ascii=False))


def emit_context(text: str, event_name: str = "UserPromptSubmit") -> None:
    """Contexto para el modelo, en los dos formatos (ver emit_decision). Si el texto está vacío no imprime nada."""
    if not text.strip():
        return
    print(json.dumps({
        "additionalContext": text,
        "hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text},
    }, ensure_ascii=False))


def first_time_in_session(event: HookEvent, label: str) -> bool:
    """
    True la primera vez que se llama con este `label` en la sesión del evento, y lo marca. Sin id de sesión
    (por ejemplo, al ejecutarlo a mano) siempre es True. Borra las marcas de hace más de una semana.
    """
    if not event.session_id:
        return True
    safe_session = "".join(char for char in event.session_id if char.isalnum() or char in "-_")
    marker = STATE_DIR / f"{safe_session}.{label}"
    if marker.exists():
        return False
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    marker.touch()
    for old in STATE_DIR.iterdir():
        try:
            if time.time() - old.stat().st_mtime > STATE_MAX_AGE_SECONDS:
                old.unlink()
        except OSError:
            pass
    return True
