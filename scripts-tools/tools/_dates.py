"""
Fechas y horas de las notas en la zona horaria del vault.

Cada instancia guarda en su configuración la opción `timezone` (por ejemplo `Europe/Madrid`), que es la misma para
todos los sistemas de un vault. Los scripts escriben las fechas en esa zona aunque el equipo esté en otra (un WSL en
UTC, un portátil de viaje), así que todas las notas del vault tienen horas comparables. Se guardan sin desfase
(`2026-12-20T22:53:37`), porque es el formato de fecha y hora que entiende Obsidian. Sin zona configurada (una
instancia antigua), se usa la hora local del equipo.

No es un comando: lo usan _notes, _shared_catalogs y los scripts de los sistemas. Solo usa la librería estándar.
"""

import json
import os
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

STAMP = "%Y-%m-%dT%H:%M:%S"
# Zona de cada carpeta de vault, junto con la fecha de sus configuraciones: si una cambia, se vuelve a leer
_zones: dict[Path, tuple[tuple, ZoneInfo | None]] = {}


def valid_timezone(name: str) -> bool:
    """Si `name` es una zona horaria IANA que este equipo conoce (`Europe/Madrid`, `UTC`...)."""
    try:
        ZoneInfo(name)
        return bool(name)
    except (ZoneInfoNotFoundError, ValueError):
        return False


def machine_timezone() -> str:
    """La zona horaria de este equipo: la de TZ, la de /etc/localtime o la de /etc/timezone; UTC si no se sabe."""
    candidates = [os.environ.get("TZ", "").lstrip(":")]
    target = os.path.realpath("/etc/localtime")
    if "zoneinfo/" in target:
        candidates.append(target.split("zoneinfo/", 1)[1])
    try:
        candidates.append(Path("/etc/timezone").read_text().strip())
    except OSError:
        pass
    return next((name for name in candidates if name and valid_timezone(name)), "UTC")


def timezone_of(path: Path) -> ZoneInfo | None:
    """
    La zona horaria del vault que contiene `path`: la opción `timezone` de la primera instancia que la tenga en la
    carpeta con `.claude/systems/` más cercana. None si no hay ninguna (se usa la hora local del equipo).
    """
    path = path.resolve()
    start = path if path.is_dir() else path.parent
    for folder in (start, *start.parents):
        configs = folder / ".claude" / "systems"
        if not configs.is_dir():
            continue
        files = sorted(configs.glob("*.json"))
        version = tuple((config.name, config.stat().st_mtime_ns) for config in files)
        if folder in _zones and _zones[folder][0] == version:
            return _zones[folder][1]
        zone = None
        for config in files:
            try:
                name = json.loads(config.read_text()).get("options", {}).get("timezone")
            except (OSError, ValueError, AttributeError):
                continue
            if name and valid_timezone(name):
                zone = ZoneInfo(name)
                break
        _zones[folder] = (version, zone)
        return zone
    return None


def now(path: Path) -> datetime:
    """La hora actual en la zona del vault de `path`."""
    zone = timezone_of(path)
    return datetime.now(zone) if zone else datetime.now()


def now_stamp(path: Path) -> str:
    """La hora actual como se escribe en las notas: `2026-12-20T22:53:37`."""
    return now(path).strftime(STAMP)


def today(path: Path) -> date:
    """El día de hoy en la zona del vault (a las 00:30 en Madrid ya es mañana aunque el equipo esté en UTC)."""
    return now(path).date()


def from_timestamp(timestamp: float, path: Path) -> str:
    """Un instante (la fecha de un archivo) en la zona del vault, como se escribe en las notas."""
    zone = timezone_of(path)
    return (datetime.fromtimestamp(timestamp, zone) if zone else datetime.fromtimestamp(timestamp)).strftime(STAMP)


def from_iso(text: str, path: Path) -> str:
    """Una fecha ISO con desfase (las de git, `%aI`) pasada a la zona del vault, como se escribe en las notas."""
    moment = datetime.fromisoformat(text.strip())
    if moment.tzinfo is not None:
        zone = timezone_of(path)
        moment = moment.astimezone(zone) if zone else moment.astimezone()
    return moment.strftime(STAMP)
