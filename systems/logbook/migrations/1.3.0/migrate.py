"""logbook 1.3.0: days linked to projects and contacts without a task, and the vault's time zone. Adds the contacts
field to the config, the timezone option (the one of the other systems of the vault, or this machine's), the
property types, the .gitattributes lines of a shared vault, and renews the logbook section of .claude/CLAUDE.md."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "..", "scripts-tools", "tools"))

import argparse
import re
import string
from pathlib import Path

import _notes
import _systems
from _dates import machine_timezone, timezone_of

SYSTEM_ID = "logbook"
OLD_HEADER = re.compile(r"^## Logbook: (.*)$", re.MULTILINE)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    instance = Path(args.instance).expanduser().resolve()
    dry = args.dry_run
    prefix = "[dry run] " if dry else ""
    config = _systems.read_instance_config(instance, SYSTEM_ID)
    if config is None:
        sys.exit(f"no {SYSTEM_ID} config in {instance}")
    manifest = _systems.load_system(SYSTEM_ID)
    locale = manifest.locale(config.get("language", "en"))
    labels = config.setdefault("labels", {})

    # 1. Config: the contacts field after the projects one, and the time zone shared with the vault
    fields = {}
    for key, value in labels.get("fields", {}).items():
        fields[key] = value
        if key == "projects":
            fields.setdefault("contacts", locale["labels"]["fields"]["contacts"])
    labels["fields"] = fields
    options = config.setdefault("options", {})
    shared = timezone_of(instance)
    options.setdefault("timezone", shared.key if shared else machine_timezone())
    print(f"{prefix}config: field contacts ({fields['contacts']}), timezone {options['timezone']}")
    attributes = _systems.missing_gitattributes(instance) if (instance / ".git").exists() else []
    if attributes:
        print(f"{prefix}.gitattributes: {', '.join(attributes)}")
    print(f"{prefix}rules: the logbook section of .claude/CLAUDE.md describes --project and --contact")
    if dry:
        return
    _systems.write_instance_config(instance, SYSTEM_ID, config)
    if attributes:
        _systems.add_gitattributes(instance)

    # 2. Property types for Obsidian
    vault = _notes.vault_of(instance, instance)
    _notes.merge_property_types(vault, {fields["contacts"]: "multitext"})

    # 3. The logbook section of .claude/CLAUDE.md
    rules = instance / _systems.INSTANCE_RULES_FILE
    text = rules.read_text() if rules.exists() else ""
    header = OLD_HEADER.search(text)
    variables = {**_systems.template_vars(labels, options), "name": manifest.name, "system": SYSTEM_ID,
                 "language": config.get("language", "en"),
                 "description": header.group(1).strip() if header else manifest.name}
    body = string.Template(manifest.template("CLAUDE.md")).safe_substitute(variables)
    rules.parent.mkdir(parents=True, exist_ok=True)
    rules.write_text(_systems.upsert_section(text, SYSTEM_ID, body))


if __name__ == "__main__":
    main()
