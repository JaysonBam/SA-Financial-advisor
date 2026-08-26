#!/usr/bin/env python3
"""Dependency-free validation for this workspace's deliberately simple skills."""

from __future__ import annotations

import re
import sys
from pathlib import Path


EXPECTED = {"financial-profile", "financial-documents", "financial-adviser", "financial-plan", "financial-review", "financial-knowledge"}


def validate_skill(path: Path) -> list[str]:
    errors = []
    skill = path / "SKILL.md"
    if not skill.exists():
        return ["SKILL.md is missing"]
    content = skill.read_text(encoding="utf-8-sig")
    match = re.match(r"^---\r?\n(?P<header>.*?)\r?\n---(?:\r?\n|$)", content, re.DOTALL)
    if not match:
        return ["frontmatter is missing or malformed"]
    fields = {}
    for line in match.group("header").splitlines():
        key, separator, value = line.partition(":")
        if not separator:
            errors.append(f"invalid frontmatter line: {line}")
        else:
            fields[key.strip()] = value.strip()
    if set(fields) != {"name", "description"}:
        errors.append(f"frontmatter fields must be exactly name and description, found {sorted(fields)}")
    name = fields.get("name", "")
    if name != path.name:
        errors.append(f"name {name!r} does not match directory {path.name!r}")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64:
        errors.append("name is not valid hyphen-case")
    description = fields.get("description", "")
    if not description or len(description) > 1024 or "<" in description or ">" in description:
        errors.append("description is empty, too long, or contains angle brackets")
    if "[TODO:" in content:
        errors.append("skill contains an unfinished TODO")
    agent = path / "agents" / "openai.yaml"
    if not agent.exists():
        errors.append("agents/openai.yaml is missing")
    else:
        agent_text = agent.read_text(encoding="utf-8-sig")
        for field in ("display_name:", "short_description:", "default_prompt:"):
            if field not in agent_text:
                errors.append(f"agents/openai.yaml is missing {field}")
        if "allow_implicit_invocation: false" in agent_text:
            errors.append("automatic skill selection is disabled")
    return errors


def main(root: Path) -> int:
    skills = root / ".agents" / "skills"
    discovered = {path.name for path in skills.iterdir() if (path / "SKILL.md").exists()}
    all_errors = []
    if discovered != EXPECTED:
        all_errors.append(f"expected exactly {sorted(EXPECTED)}, found {sorted(discovered)}")
    for name in sorted(discovered):
        all_errors.extend(f"{name}: {error}" for error in validate_skill(skills / name))
    if all_errors:
        print("\n".join(all_errors))
        return 1
    print(f"Validated {len(discovered)} skills: {', '.join(sorted(discovered))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(__file__).resolve().parents[1]))
