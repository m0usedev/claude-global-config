#!/usr/bin/env python3
import os
import sys

venv_python = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "venv", "bin", "python3"))

if os.path.exists(venv_python) and sys.executable != venv_python:
    os.execv(venv_python, [venv_python] + sys.argv)

"""
Comprueba que este equipo tiene todo lo que necesita claude-global-config y si el repo tiene actualizaciones.

Solo lee: dice qué falta y cómo arreglarlo, pero no arregla nada.
Solo usa la librería estándar, así que funciona aunque todavía no exista el venv.
También muestra los sistemas instalables (~/.claude/systems): cuáles hay, cuáles están instalados en este equipo
y si sus instancias tienen actualizaciones pendientes.

Uso:
  check_claude_config               informe agrupado por áreas, con la solución bajo cada fallo
  check_claude_config --no-fetch    sin hacer git fetch antes de buscar actualizaciones
  check_claude_config --json        el resultado en JSON (lo usa la skill install-update-claude-config)

Termina con código 1 si falta algo o el repo está desactualizado.
"""

import argparse
import json
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import _style as style

CLAUDE_DIR = Path.home() / ".claude"
SCRIPTS_DIR = CLAUDE_DIR / "scripts-tools"
TOOLS_DIR = SCRIPTS_DIR / "tools"
VENV_PYTHON = SCRIPTS_DIR / "venv" / "bin" / "python3"
BIN_DIR = Path.home() / ".local" / "bin"
MACHINE_SETTINGS = CLAUDE_DIR / "settings.machine.json"
WORKSPACE_FILE = CLAUDE_DIR / "workspace.machine.json"
ALIAS_LINE = ("alias claude='claude --settings \"$HOME/.claude/settings.machine.json\" "
              "--plugin-dir \"$HOME/.claude/systems-enabled\"'")
# Lo que tiene que cargar el alias: los ajustes del equipo y los plugins de los sistemas instalados
ALIAS_PARTS = ("settings.machine.json", "systems-enabled")
UPDATE_SYSTEMS = "ask Claude to update the installed systems (skill install-update-systems)"

REQUIRED_COMMANDS = {
    "git": "sudo apt install git",
    "jq": "sudo apt install jq",
    "python3": "sudo apt install python3",
    "claude": "follow https://code.claude.com/docs/en/setup",
}
OPTIONAL_COMMANDS = {
    "code": "in VS Code: Command Palette > Shell Command: Install 'code' command in PATH",
    "gh": "sudo apt install gh, then gh auth login (lets Claude browse your GitHub repos)",
}

# Estados que indican que la instalación está incompleta (el script termina con 1 si aparece alguno)
FAILING_STATUSES = {"missing", "outdated"}


@dataclass
class CheckResult:
    """Resultado de una comprobación. `fix` es el comando o la acción que lo soluciona, si la hay."""
    group: str
    name: str
    status: str     # ok | missing | outdated | warning | info
    detail: str
    fix: str = ""


def run(command: list[str], timeout: int = 20) -> subprocess.CompletedProcess:
    """Ejecuta un comando y captura su salida. Un código de salida distinto de cero se devuelve, no se lanza."""
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout)


def check_commands() -> list[CheckResult]:
    """Los comandos del sistema obligatorios y opcionales están en el PATH."""
    results = []
    for command, fix in REQUIRED_COMMANDS.items():
        found = shutil.which(command)
        results.append(CheckResult("system", command, "ok" if found else "missing", found or "not found", "" if found else fix))
    for command, fix in OPTIONAL_COMMANDS.items():
        found = shutil.which(command)
        results.append(CheckResult("system", command, "ok" if found else "warning", found or "not found (optional)", "" if found else fix))
    return results


def check_python_venv() -> CheckResult:
    """python3-venv está instalado (sin ensurepip, `python3 -m venv` no puede crear el venv)."""
    result = run(["python3", "-c", "import ensurepip"])
    if result.returncode == 0:
        return CheckResult("system", "python3-venv", "ok", "available")
    return CheckResult("system", "python3-venv", "missing", "ensurepip not available", "sudo apt install python3-venv")


def check_repo(fetch: bool) -> list[CheckResult]:
    """~/.claude es un repo git con origin, sus cambios locales y cuánto se separa de su upstream."""
    git = ["git", "-C", str(CLAUDE_DIR)]
    if run([*git, "rev-parse", "--is-inside-work-tree"]).returncode != 0:
        return [CheckResult("repo", "git repo", "missing", f"{CLAUDE_DIR} is not a git repo", "see README, step 3")]

    origin = run([*git, "remote", "get-url", "origin"]).stdout.strip()
    branch = run([*git, "branch", "--show-current"]).stdout.strip()
    changes = [line for line in run([*git, "status", "--porcelain"]).stdout.splitlines() if line]
    results = [
        CheckResult("repo", "origin", "ok" if origin else "missing", origin or "no origin remote", "" if origin else "git remote add origin <url>"),
        CheckResult("repo", "branch", "info", branch or "detached HEAD"),
        CheckResult("repo", "local changes", "warning" if changes else "ok", f"{len(changes)} changed files" if changes else "clean",
                    "commit or stash them before pulling" if changes else ""),
    ]

    # Compara con la rama upstream después del fetch, para que "behind" refleje el remoto
    if fetch and origin:
        fetched = run([*git, "fetch", "--quiet", "origin"], timeout=60)
        if fetched.returncode != 0:
            results.append(CheckResult("repo", "fetch", "warning", fetched.stderr.strip() or "git fetch failed"))
    counts = run([*git, "rev-list", "--left-right", "--count", "HEAD...@{u}"])
    if counts.returncode != 0:
        results.append(CheckResult("repo", "upstream", "warning", f"branch '{branch}' has no upstream"))
        return results
    ahead, behind = (int(value) for value in counts.stdout.split())
    upstream = run([*git, "rev-parse", "--abbrev-ref", "@{u}"]).stdout.strip()
    if behind:
        results.append(CheckResult("repo", "updates", "outdated", f"{behind} commits behind {upstream}", "git pull"))
    else:
        results.append(CheckResult("repo", "updates", "ok", f"up to date with {upstream}"))
    if ahead:
        results.append(CheckResult("repo", "unpushed", "info", f"{ahead} local commits not in {upstream}"))
    return results


def check_venv() -> list[CheckResult]:
    """El venv de scripts-tools existe y tiene instaladas todas las dependencias fijadas."""
    if not VENV_PYTHON.exists():
        fix = f"cd {SCRIPTS_DIR} && python3 -m venv venv && ./venv/bin/pip install -r requirements.txt"
        return [CheckResult("scripts-tools", "venv", "missing", f"{VENV_PYTHON} not found", fix)]

    installed = {line.lower() for line in run([str(VENV_PYTHON), "-m", "pip", "freeze"]).stdout.splitlines()}
    required = [
        line.strip() for line in (SCRIPTS_DIR / "requirements.txt").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    missing = [requirement for requirement in required if requirement.lower() not in installed]
    results = [CheckResult("scripts-tools", "venv", "ok", str(VENV_PYTHON))]
    if missing:
        fix = f"{VENV_PYTHON} -m pip install -r {SCRIPTS_DIR / 'requirements.txt'}"
        results.append(CheckResult("scripts-tools", "requirements", "missing", ", ".join(missing), fix))
    else:
        results.append(CheckResult("scripts-tools", "requirements", "ok", f"{len(required)} packages"))
    return results


def check_symlinks() -> list[CheckResult]:
    """Cada tools/*.py tiene su comando en ~/.local/bin y ningún enlace apunta a un script borrado."""
    install = f"python3 {SCRIPTS_DIR / 'install.py'}"
    results = []
    for script in sorted(TOOLS_DIR.glob("[!_]*.py")):
        link = BIN_DIR / script.stem
        if link.is_symlink() and link.resolve() == script.resolve():
            results.append(CheckResult("commands", script.stem, "ok", str(link)))
        elif link.exists() and not link.is_symlink():
            results.append(CheckResult("commands", script.stem, "warning", f"{link} exists and is not a symlink"))
        else:
            results.append(CheckResult("commands", script.stem, "missing", "not linked", install))

    # Enlaces que han quedado de scripts que ya no existen
    for link in sorted(BIN_DIR.glob("*")) if BIN_DIR.exists() else []:
        target = Path(os.readlink(link)) if link.is_symlink() else None
        if target and target.parent == TOOLS_DIR and not target.exists():
            results.append(CheckResult("commands", link.name, "warning", f"broken link to {target}", f"rm {link}"))
    return results


def check_tool_docs() -> CheckResult:
    """Todos los scripts tienen docstring, porque es la ayuda que muestra claude_tools."""
    from claude_tools import collect_internal, collect_tools

    undocumented = [tool.name for tool in collect_tools() + collect_internal() if not tool.docstring]
    if undocumented:
        return CheckResult("commands", "docstrings", "warning", "no docstring: " + ", ".join(undocumented),
                           "add a Spanish docstring with a summary and Uso: (see .claude/CLAUDE.md)")
    return CheckResult("commands", "docstrings", "ok", "every command and internal utility documented (claude_tools)")


def check_path() -> CheckResult:
    """~/.local/bin está en el PATH, así que los comandos se ejecutan desde cualquier sitio."""
    on_path = str(BIN_DIR) in os.environ.get("PATH", "").split(os.pathsep)
    if on_path:
        return CheckResult("commands", "PATH", "ok", f"{BIN_DIR} is on the PATH")
    return CheckResult("commands", "PATH", "missing", f"{BIN_DIR} is not on the PATH", 'add export PATH="$HOME/.local/bin:$PATH" to your shell rc file')


def check_statusline() -> CheckResult:
    """statusline.sh es ejecutable (Claude Code lo ejecuta directamente)."""
    statusline = CLAUDE_DIR / "statusline.sh"
    if os.access(statusline, os.X_OK):
        return CheckResult("claude", "statusline", "ok", "executable")
    return CheckResult("claude", "statusline", "missing", "not executable", f"chmod +x {statusline}")


def check_machine_settings() -> CheckResult:
    """settings.machine.json existe, es un JSON válido, y qué acceso base fija."""
    choose = f"python3 {TOOLS_DIR / 'manage_permission_directories.py'} set-base-access <full|project>"
    if not MACHINE_SETTINGS.exists():
        return CheckResult("claude", "machine settings", "missing", "base access not chosen yet", choose)
    try:
        directories = json.loads(MACHINE_SETTINGS.read_text()).get("permissions", {}).get("additionalDirectories", [])
    except json.JSONDecodeError as error:
        return CheckResult("claude", "machine settings", "missing", f"invalid JSON: {error}", f"fix {MACHINE_SETTINGS}")
    base = "full computer" if "/" in directories else "only where Claude is opened"
    return CheckResult("claude", "machine settings", "ok", f"base access: {base}")


def check_workspace() -> CheckResult:
    """Las carpetas de proyectos son opcionales: avisa si no hay ninguna o si alguna ya no existe."""
    add_root = "run manage_workspace (guided menu) to add the folders that hold your projects"
    if not WORKSPACE_FILE.exists():
        return CheckResult("claude", "workspace", "warning", "no project roots configured (optional)", add_root)
    try:
        data = json.loads(WORKSPACE_FILE.read_text())
    except json.JSONDecodeError as error:
        return CheckResult("claude", "workspace", "missing", f"invalid JSON: {error}", f"fix {WORKSPACE_FILE}")
    roots = [root["path"] for root in data.get("roots", [])]
    gone = [root for root in roots if not Path(root).expanduser().is_dir()]
    if gone:
        return CheckResult("claude", "workspace", "warning", "roots not found: " + ", ".join(gone),
                           f"python3 {TOOLS_DIR / 'manage_workspace.py'} remove-root <path>")
    github = data.get("github_user") or "no GitHub user"
    return CheckResult("claude", "workspace", "ok" if roots else "warning", f"{len(roots)} roots, {github}", "" if roots else add_root)


def check_alias() -> CheckResult:
    """El archivo rc de la shell define el alias `claude` que carga settings.machine.json."""
    shell_rc = Path.home() / (".zshrc" if os.environ.get("SHELL", "").endswith("zsh") else ".bashrc")
    content = shell_rc.read_text() if shell_rc.exists() else ""
    alias = next((line for line in content.splitlines() if line.strip().startswith("alias claude=")), "")
    if alias and all(part in alias for part in ALIAS_PARTS):
        return CheckResult("claude", "claude alias", "ok", f"defined in {shell_rc}")
    if alias:
        return CheckResult("claude", "claude alias", "outdated", f"in {shell_rc} it doesn't load " + " and ".join(
            part for part in ALIAS_PARTS if part not in alias), f"replace it in {shell_rc} with: {ALIAS_LINE}")
    return CheckResult("claude", "claude alias", "missing", f"not defined in {shell_rc}", f"add to {shell_rc}: {ALIAS_LINE}")


def check_system(manifest, registry) -> list[CheckResult]:
    """Un sistema del catálogo: si está instalado, si su plugin está activo y si cada instancia está al día."""
    import _systems

    instances = registry.instances(manifest.id)
    if not instances:
        return [CheckResult("systems", manifest.id, "info", f"v{manifest.version} available, not installed (optional)",
                            "to install it, ask Claude (skill install-update-systems)")]
    results = []
    if not _systems.plugin_enabled(manifest):
        results.append(CheckResult("systems", f"{manifest.id} plugin", "missing", "installed but its plugin is not enabled",
                                   f"python3 {SCRIPTS_DIR / 'internal' / 'systems.py'} enable {manifest.id}"))
    for registered in instances:
        state = _systems.instance_state(manifest, registered)
        name = f"{manifest.id} {state.path}"
        if not state.exists:
            results.append(CheckResult("systems", name, "missing", "instance folder not found",
                                       "ask Claude to repair it (moved: install it again at the new path; removed: uninstall it)"))
        elif state.config is None:
            results.append(CheckResult("systems", name, "missing", "the folder has no instance config", UPDATE_SYSTEMS))
        elif not state.up_to_date:
            detail = f"v{state.version} → v{state.available_version} ({len(state.pending)} migrations pending)"
            results.append(CheckResult("systems", name, "outdated", detail, UPDATE_SYSTEMS))
        else:
            results.append(CheckResult("systems", name, "ok", f"v{state.version}, notes in {state.config.get('language')}"))
    return results


def check_systems() -> list[CheckResult]:
    """Los sistemas instalables del catálogo y sus instancias en este equipo. Instalar uno es opcional."""
    import _systems

    try:
        manifests = _systems.available_systems()
        registry = _systems.Registry()
        results = [result for manifest in manifests.values() for result in check_system(manifest, registry)]
    except _systems.SystemsError as error:
        return [CheckResult("systems", "systems", "missing", str(error), "fix the file named in the error")]
    if any(registry.instances(system_id) for system_id in manifests) and not _systems.obsidian_installed():
        results.append(CheckResult("systems", "obsidian", "warning", "not found: it is the app to read and edit the notes",
                                   "install it from https://obsidian.md (the systems work without it)"))
    return results or [CheckResult("systems", "systems", "info", f"no systems in {_systems.SYSTEMS_DIR}")]


def collect_results(fetch: bool) -> list[CheckResult]:
    """Ejecuta todas las comprobaciones en el orden en que se muestran."""
    return [
        *check_commands(),
        check_python_venv(),
        *check_repo(fetch),
        *check_venv(),
        *check_symlinks(),
        check_tool_docs(),
        check_path(),
        check_statusline(),
        check_machine_settings(),
        check_workspace(),
        check_alias(),
        *check_systems(),
    ]


def print_report(results: list[CheckResult]) -> None:
    """Informe legible agrupado por áreas, con la solución bajo cada comprobación que falla."""
    print(style.title("claude-global-config check"))
    width = max(len(result.name) for result in results)
    group = None
    for result in results:
        if result.group != group:
            group = result.group
            print(style.section(group))
        detail = style.muted(result.detail) if result.status == "ok" else result.detail
        print(style.hanging(f"  {style.symbol(result.status)} {style.pad(result.name, width)}  ", detail))
        if result.fix:
            print(style.hint(result.fix, indent=width + 4))

    # Línea de resumen: lo que necesita atención, de un vistazo
    counts = {status: sum(1 for result in results if result.status == status) for status in style.STATUS}
    failing = counts["missing"] + counts["outdated"]
    summary = style.paint(f"{failing} to fix", "red", "bold") if failing else style.paint("nothing to fix", "green", "bold")
    totals = style.muted(f"{counts['ok']} ok · {counts['warning']} warnings")
    print(f"\n  {summary}  {totals}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Comprueba la instalación de claude-global-config en este equipo.")
    parser.add_argument("--json", action="store_true", help="muestra el resultado en JSON")
    parser.add_argument("--no-fetch", action="store_true", help="no hace git fetch antes de buscar actualizaciones")
    args = parser.parse_args()

    results = collect_results(fetch=not args.no_fetch)
    if args.json:
        print(json.dumps([asdict(result) for result in results], indent=2, ensure_ascii=False))
    else:
        print_report(results)
    sys.exit(1 if any(result.status in FAILING_STATUSES for result in results) else 0)


if __name__ == "__main__":
    main()
