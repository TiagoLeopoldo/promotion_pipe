"""Testes de conformidade de metadados de skills pp_* e manual do Meta Muse."""

from __future__ import annotations

import re
from pathlib import Path
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "automation" / "skills"
SNAKE_CASE_PP = re.compile(r"^pp_[a-z0-9]+(?:_[a-z0-9]+)*$")
REQUIRED_KEYS = {"name", "title", "description", "category", "include_in_prompt"}
VALID_MUSE_CATEGORIES = {
    "Work and knowledge",
    "Shopping",
    "Travel and local plans",
    "Health and fitness",
}


def test_skills_yaml_conformity_and_prompt_exclusivity() -> None:
    assert SKILLS_DIR.is_dir()
    skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
    assert skill_dirs, "Nenhuma skill pp_* encontrada."

    prompt_enabled: list[str] = []

    for skill_dir in skill_dirs:
        assert SNAKE_CASE_PP.fullmatch(skill_dir.name), f"Diretório inválido: {skill_dir.name}"
        yaml_path = skill_dir / "skill.yaml"
        md_path = skill_dir / "SKILL.md"
        assert yaml_path.is_file(), f"skill.yaml ausente em {skill_dir.name}"
        assert md_path.is_file(), f"SKILL.md ausente em {skill_dir.name}"

        data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        assert isinstance(data, dict)
        assert REQUIRED_KEYS.issubset(data.keys())
        assert data["name"] == skill_dir.name
        assert data["category"] in VALID_MUSE_CATEGORIES
        assert isinstance(data["include_in_prompt"], bool)
        if data["include_in_prompt"]:
            prompt_enabled.append(data["name"])

    assert prompt_enabled == ["pp_orchestrator"]


def test_muse_manual_exists_and_root_agents_untouched() -> None:
    muse_manual = REPO_ROOT / "automation" / "muse" / "MUSE_AGENTS.md"
    assert muse_manual.is_file()
    root_agents = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "AI-Assisted Spec-Driven Development" in root_agents
