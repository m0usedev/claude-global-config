#!/usr/bin/env python3
"""Render the session model, agent mode, context usage and account-wide Copilot quota."""

import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


CACHE_SECONDS = 300
RETRY_SECONDS = 60
TAIL_CHUNK = 64 * 1024
MODE_EVENTS = {"session.mode_changed": "newMode", "assistant.turn_start": "agentMode"}


class NoRedirect(HTTPRedirectHandler):
    """Keep the authentication header on GitHub's API host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_account(path: Path) -> tuple[str, str]:
    """Use Copilot's active GitHub account, which may differ from gh's account."""
    text = path.read_text()
    config = json.loads("\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("//")
    ))
    user = config["lastLoggedInUser"]
    if user["host"].rstrip("/") != "https://github.com":
        raise ValueError("Unsupported GitHub host")
    login = user["login"]
    prefix = f'{user["host"]}:{login}'
    tokens = config["authTokens"]
    credential = tokens.get(prefix + ":github") or tokens.get(prefix)
    if not credential or not credential.get("token"):
        raise ValueError("No stored GitHub credential")
    return login, credential["token"]


def fetch_quota(login: str, token: str) -> dict:
    """Return only billing fields; never persist credentials or the full profile."""
    request = Request(
        "https://api.github.com/copilot_internal/user",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": "copilot-statusline",
        },
    )
    with build_opener(NoRedirect).open(request, timeout=3) as response:
        data = json.load(response)
    if data["login"].casefold() != login.casefold():
        raise ValueError("Quota account mismatch")
    return {
        key: data.get(key)
        for key in (
            "token_based_billing", "quota_snapshots",
            "quota_reset_date_utc", "quota_reset_date",
        )
    }


def read_cache(path: Path) -> dict:
    """A missing cache is normal on first use or after changing accounts."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError("Invalid cache")
    return data


def write_cache(path: Path, cache: dict) -> None:
    """Replace the cache atomically so concurrent footers never read partial JSON."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as file:
            name = file.name
            json.dump(cache, file)
        os.replace(name, path)
    finally:
        if name is not None and os.path.exists(name):
            os.unlink(name)


def number(value: object) -> float | None:
    """Reject missing and non-finite API values rather than inventing zero usage."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def format_number(value: float) -> str:
    """Keep fractional credits visible without padding whole numbers."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def format_quota(data: dict) -> str:
    """Prefer the plan's premium quota; chat is the fallback for free accounts."""
    snapshots = data.get("quota_snapshots") or {}
    quota = None
    for key in ("premium_interactions", "chat"):
        candidate = snapshots.get(key) or {}
        limit = number(candidate.get("entitlement"))
        if candidate.get("has_quota", True) and (
            candidate.get("unlimited") or (limit is not None and limit > 0)
        ):
            quota = candidate
            break
    if quota is None:
        return "🎯 cuota: no disponible"
    unit = "créditos" if quota.get(
        "token_based_billing", data.get("token_based_billing")
    ) else "solicitudes premium"
    if quota.get("unlimited"):
        return f"🎯 {unit}: sin límite"
    limit = number(quota.get("entitlement"))
    used = number(quota.get("credits_used")) if unit == "créditos" else None
    if used is None:
        remaining = number(quota.get("quota_remaining"))
        if remaining is None:
            remaining = number(quota.get("remaining"))
        if remaining is not None:
            used = max(0, limit - remaining)
    remaining_pct = number(quota.get("percent_remaining"))
    percentage = 100 - remaining_pct if remaining_pct is not None else (
        100 * used / limit if used is not None else None
    )
    parts = []
    if percentage is not None:
        parts.append(f"{format_number(percentage)}%")
    if used is not None:
        parts.append(f"{format_number(used)} / {format_number(limit)} {unit}")
    return "🎯 plan: " + (" · ".join(parts) if parts else "no disponible")


def format_reset(data: dict, now: float) -> tuple[str, bool]:
    """Use the server's reset date and display it in the machine's local timezone."""
    value = data.get("quota_reset_date_utc") or data.get("quota_reset_date")
    if not value:
        return "⏳ reinicio: no disponible", False
    reset = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if reset.tzinfo is None:
        reset = reset.replace(tzinfo=timezone.utc)
    seconds = reset.timestamp() - now
    if seconds <= 0:
        return "⏳ reinicio: pendiente de actualizar", True
    minutes = int(seconds // 60)
    days, hours = divmod(minutes // 60, 24)
    if days:
        countdown = f"{days}d {hours}h"
    elif hours:
        countdown = f"{hours}h {minutes % 60}m"
    else:
        countdown = f"{minutes}m" if minutes else "<1m"
    return f"⏳ reinicio: {reset.astimezone():%d/%m %H:%M} (en {countdown})", False


def mode_from_events(path: Path) -> str | None:
    """The status JSON has no mode, so read the newest mode event from the end of the transcript."""
    with path.open("rb") as file:
        position = file.seek(0, os.SEEK_END)
        partial = b""
        while position > 0:
            size = min(TAIL_CHUNK, position)
            position -= size
            file.seek(position)
            lines = (file.read(size) + partial).split(b"\n")
            partial = lines.pop(0) if position > 0 else b""
            for line in reversed(lines):
                if not any(f'"{name}"'.encode() in line for name in MODE_EVENTS):
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                key = MODE_EVENTS.get(event.get("type"))
                mode = (event.get("data") or {}).get(key) if key else None
                if isinstance(mode, str) and mode:
                    return mode
    return None


def mode_from_launch(home: Path) -> str | None:
    """Before the first event, the mode is the one copilot was started with, else defaultMode."""
    pid = os.getppid()
    for _ in range(5):
        try:
            args = Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")
            pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
        if os.path.basename(args[0]) != "copilot":
            continue
        for index, arg in enumerate(args):
            if arg == "--mode" and index + 1 < len(args):
                return args[index + 1]
            if arg.startswith("--mode="):
                return arg.split("=", 1)[1]
            if arg in ("--autopilot", "--plan"):
                return arg[2:]
        break
    try:
        mode = json.loads((home / ".copilot/settings.json").read_text()).get("defaultMode")
    except (OSError, ValueError, AttributeError):
        mode = None
    return mode if isinstance(mode, str) and mode else "interactive"


def session_mode(status: dict, home: Path) -> str | None:
    """Missing transcripts or unreadable data fall back to the launch mode."""
    transcript = status.get("transcript_path")
    if not transcript and status.get("session_id"):
        transcript = home / ".copilot/session-state" / status["session_id"]
    if transcript:
        path = Path(transcript)
        if path.is_dir():
            path = path / "events.jsonl"
        try:
            mode = mode_from_events(path)
            if mode:
                return mode
        except OSError:
            pass
    return mode_from_launch(home)


def main() -> None:
    """Keep context rendering independent of authentication, network and cache errors."""
    home = Path.home()
    try:
        status = json.load(sys.stdin)
        percentage = number((status.get("context_window") or {}).get("used_percentage"))
    except (ValueError, TypeError, AttributeError):
        status, percentage = {}, None
    if os.environ.get("COPILOT_STATUSLINE_DEBUG"):
        (home / ".copilot/statusline-input.json").write_text(json.dumps(status))
    context = f"{percentage:.0f}%" if percentage is not None else "no disponible"
    parts = [f"📊 ctx: {context}"]
    model = status.get("model") or {}
    model_name = (model.get("display_name") or model.get("id")) if isinstance(model, dict) else model
    mode = session_mode(status, home)
    if mode:
        parts.insert(0, f"🧭 modo: {mode}")
    if model_name:
        parts.insert(0, f"[{model_name}]")
    now = time.time()
    try:
        login, token = read_account(home / ".copilot/config.json")
        account = hashlib.sha256(login.casefold().encode()).hexdigest()[:16]
        cache_root = Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache")
        path = cache_root / "copilot-statusline" / f"{account}.json"
        try:
            cache = read_cache(path)
        except (OSError, ValueError):
            cache = {}
        if cache.get("expires_at", 0) <= now:
            try:
                data = fetch_quota(login, token)
                cache = {"data": data, "expires_at": now + CACHE_SECONDS, "stale": False}
            except (OSError, URLError, ValueError, KeyError, TypeError):
                cache = {
                    "data": cache.get("data"), "expires_at": now + RETRY_SECONDS,
                    "stale": True,
                }
            try:
                write_cache(path, cache)
            except OSError:
                print("Copilot statusline: no se pudo guardar la caché.", file=sys.stderr)
        data = cache.get("data")
        stale = cache.get("stale", False)
        if data:
            reset, expired = format_reset(data, now)
            parts.append("🎯 cuota: pendiente de actualizar" if expired else format_quota(data))
            parts.append(reset)
            if stale:
                parts.append("⚠ datos en caché")
        else:
            parts.append("🎯 cuota: no disponible (GitHub)")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        parts.append("🎯 cuota: no disponible (autenticación o datos)")
    print(" | ".join(parts))


if __name__ == "__main__":
    main()
