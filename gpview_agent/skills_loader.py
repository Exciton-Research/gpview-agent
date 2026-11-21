"""Load Hermes-format skills shipped with this agent."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent / "skills"


def _frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    meta: dict[str, str] = {}
    for line in text[3:end].splitlines():
        if ":" in line and not line.startswith(" "):
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    body = text[end + 4 :].lstrip("\n")
    return meta, body


def load_skills() -> dict[str, dict[str, str]]:
    skills: dict[str, dict[str, str]] = {}
    if not ROOT.exists():
        return skills
    for path in sorted(ROOT.glob("*/SKILL.md")):
        meta, body = _frontmatter(path.read_text())
        name = meta.get("name", path.parent.name)
        skills[name] = {
            "name": name,
            "description": meta.get("description", ""),
            "body": body,
            "path": str(path),
        }
    return skills


def steps_of(body: str) -> list[str]:
    lines = []
    capture = False
    for line in body.splitlines():
        if line.startswith("## Steps"):
            capture = True
            continue
        if capture and line.startswith("## "):
            break
        if capture and line.strip():
            lines.append(line.strip())
    return lines
