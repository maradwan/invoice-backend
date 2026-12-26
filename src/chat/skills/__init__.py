"""Skills: instructions the agent loads only when a task needs them.

The model always sees each skill's name and description, and reads the full text with load_skill.
"""
from pathlib import Path


def _read(path: Path) -> dict:
    _, header, body = path.read_text(encoding="utf-8").split("---", 2)
    fields = dict(line.split(":", 1) for line in header.strip().splitlines())
    return {"name": fields["name"].strip(), "description": fields["description"].strip(), "body": body.strip()}


SKILLS = {skill["name"]: skill for skill in map(_read, sorted(Path(__file__).parent.glob("*.md")))}
