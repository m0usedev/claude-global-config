"""docs 1.1.0: add the `links` option (default `markdown`) to the instance config and its line to the docs section."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "..", "scripts-tools", "tools"))

import argparse
from pathlib import Path

import _systems

SYSTEM_ID = "docs"
DEFAULT_LINKS = "markdown"
ANCHOR = "Follow the docs:docs skill"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    instance = Path(args.instance).expanduser()
    prefix = "[dry run] " if args.dry_run else ""

    config = _systems.read_instance_config(instance, SYSTEM_ID)
    if config is None:
        sys.exit(f"no {SYSTEM_ID} config in {instance}")
    options = config.setdefault("options", {})
    if "links" in options:
        print(f"{prefix}config: links already set ({options['links']})")
    else:
        options["links"] = DEFAULT_LINKS
        print(f"{prefix}config: add links={DEFAULT_LINKS}")
        if not args.dry_run:
            _systems.write_instance_config(instance, SYSTEM_ID, config)

    rules = instance / _systems.INSTANCE_RULES_FILE
    text = rules.read_text() if rules.exists() else ""
    start, end = _systems.section_markers(SYSTEM_ID)
    if start not in text or end not in text:
        print(f"{prefix}rules: no {SYSTEM_ID} section in {rules}, nothing to add")
        return
    before, rest = text.split(start, 1)
    section, after = rest.split(end, 1)
    if "Link notes with" in section:
        print(f"{prefix}rules: the docs section already has its links line")
    elif ANCHOR not in section:
        print(f"{prefix}rules: '{ANCHOR}' not found in the docs section, add the links line by hand")
    else:
        line = f"Link notes with `{options['links']}` links. "
        section = section.replace(ANCHOR, line + ANCHOR, 1)
        print(f"{prefix}rules: add the links line to the docs section")
        if not args.dry_run:
            rules.write_text(before + start + section + end + after)


if __name__ == "__main__":
    main()
