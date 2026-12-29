"""Fonte única de verdade para versão semântica e compatibilidade do promotion_pipe."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from automation.core.config import validate_project_slug
from automation.core.contracts import ValidationError

CORE_VERSION: str = "0.1.0"
SKILLS_COMPATIBILITY_RANGE: str = ">=0.1.0,<0.2.0"
WORKSPACE_SCHEMA_VERSION: str = "1.0.0"
SQLITE_SCHEMA_VERSION: int = 1

AUTHORIZED_PP_SKILLS: tuple[str, ...] = (
    "pp_analytics",
    "pp_content_production",
    "pp_infra_channels",
    "pp_orchestrator",
    "pp_publishing",
    "pp_strategy_brand",
)

REQUIRED_SKILL_YAML_KEYS: tuple[str, ...] = (
    "name",
    "title",
    "description",
    "category",
    "include_in_prompt",
)

_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_COMPARATOR_RE = re.compile(r"^(>=|<=|==|>|<)\s*(\d+\.\d+\.\d+)$")


def parse_semver(version_str: str) -> tuple[int, int, int]:
    """Valida e converte string SemVer MAJOR.MINOR.PATCH em tupla numérica."""
    match = _SEMVER_RE.fullmatch(version_str.strip())
    if not match:
        raise ValidationError(
            f"Versão SemVer inválida: '{version_str}'. Esperado MAJOR.MINOR.PATCH.",
            code="VERSION_INVALID",
        )
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def satisfies_semver_range(version_str: str, range_expr: str) -> bool:
    """Avalia se uma versão SemVer satisfaz comparadores separados por vírgula."""
    version_tuple = parse_semver(version_str)
    clauses = [c.strip() for c in range_expr.split(",") if c.strip()]
    if not clauses:
        raise ValidationError(
            f"Faixa SemVer vazia ou inválida: '{range_expr}'.",
            code="VERSION_INVALID",
        )
    for clause in clauses:
        match = _COMPARATOR_RE.fullmatch(clause)
        if not match:
            raise ValidationError(
                f"Comparador SemVer inválido: '{clause}'.",
                code="VERSION_INVALID",
            )
        op, target_str = match.group(1), match.group(2)
        target_tuple = parse_semver(target_str)
        if op == ">=" and not (version_tuple >= target_tuple):
            return False
        if op == "<=" and not (version_tuple <= target_tuple):
            return False
        if op == ">" and not (version_tuple > target_tuple):
            return False
        if op == "<" and not (version_tuple < target_tuple):
            return False
        if op == "==" and not (version_tuple == target_tuple):
            return False
    return True


def _strip_yaml_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def parse_skill_yaml_minimal(yaml_path: Path) -> dict[str, Any]:
    """Parser 100% Python stdlib para metadados planos de skill.yaml."""
    if not yaml_path.is_file():
        raise ValidationError(
            f"Arquivo skill.yaml ausente: {yaml_path}",
            code="VERSION_INCOMPATIBLE",
        )
    parsed: dict[str, Any] = {}
    for line_no, raw_line in enumerate(
        yaml_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in stripped:
            raise ValidationError(
                f"Linha inválida em {yaml_path}:{line_no}.",
                code="VERSION_INCOMPATIBLE",
            )
        key, raw_val = stripped.split(":", maxsplit=1)
        key = key.strip()
        val_str = raw_val.strip()
        if val_str in {"true", "True"}:
            parsed[key] = True
        elif val_str in {"false", "False"}:
            parsed[key] = False
        else:
            parsed[key] = _strip_yaml_quotes(val_str)
    return parsed


def get_version_info(root_dir: Path) -> dict[str, Any]:
    """Retorna metadados determinísticos de versão do núcleo, skills e schema."""
    _ = root_dir.resolve()
    return {
        "core_version": CORE_VERSION,
        "skills_compatibility_range": SKILLS_COMPATIBILITY_RANGE,
        "workspace_schema_version": WORKSPACE_SCHEMA_VERSION,
        "authorized_skills": list(AUTHORIZED_PP_SKILLS),
    }


def _check_single_skill(skills_dir: Path, skill_name: str) -> dict[str, Any]:
    skill_dir = skills_dir / skill_name
    if not skill_dir.is_dir():
        raise ValidationError(
            f"Skill autorizada ausente: {skill_name}",
            code="VERSION_INCOMPATIBLE",
            details={"skill": skill_name},
        )
    if not (skill_dir / "SKILL.md").is_file():
        raise ValidationError(
            f"SKILL.md ausente em {skill_name}",
            code="VERSION_INCOMPATIBLE",
            details={"skill": skill_name},
        )

    meta = parse_skill_yaml_minimal(skill_dir / "skill.yaml")
    missing_keys = [k for k in REQUIRED_SKILL_YAML_KEYS if k not in meta]
    if missing_keys:
        raise ValidationError(
            f"Chaves obrigatórias ausentes em {skill_name}/skill.yaml: {missing_keys}",
            code="VERSION_INCOMPATIBLE",
            details={"skill": skill_name, "missing_keys": missing_keys},
        )
    if meta["name"] != skill_name:
        raise ValidationError(
            f"Nome divergente em {skill_name}/skill.yaml: '{meta['name']}'",
            code="VERSION_INCOMPATIBLE",
            details={"skill": skill_name, "declared_name": meta["name"]},
        )
    expected_prompt = skill_name == "pp_orchestrator"
    if meta["include_in_prompt"] is not expected_prompt:
        raise ValidationError(
            f"include_in_prompt inválido em {skill_name}: esperado {expected_prompt}",
            code="VERSION_INCOMPATIBLE",
            details={"skill": skill_name, "include_in_prompt": meta["include_in_prompt"]},
        )

    min_core = meta.get("min_core_version")
    if isinstance(min_core, str) and min_core.strip():
        if parse_semver(CORE_VERSION) < parse_semver(min_core):
            raise ValidationError(
                f"Skill '{skill_name}' exige core >= {min_core}, mas o núcleo é {CORE_VERSION}.",
                code="VERSION_INCOMPATIBLE",
                details={"skill": skill_name, "min_core_version": min_core, "core_version": CORE_VERSION},
            )

    core_range = meta.get("core_version_range")
    if isinstance(core_range, str) and core_range.strip():
        if not satisfies_semver_range(CORE_VERSION, core_range):
            raise ValidationError(
                f"Skill '{skill_name}' exige faixa '{core_range}', incompatível com {CORE_VERSION}.",
                code="VERSION_INCOMPATIBLE",
                details={"skill": skill_name, "core_version_range": core_range, "core_version": CORE_VERSION},
            )

    return {
        "name": skill_name,
        "include_in_prompt": bool(meta["include_in_prompt"]),
        "compatible": True,
    }


def check_compatibility(
    root_dir: Path,
    project_slug: str | None = None,
) -> dict[str, Any]:
    """Valida compatibilidade entre núcleo, as 6 skills pp_* e schema de workspace."""
    resolved_root = root_dir.resolve()
    if not satisfies_semver_range(CORE_VERSION, SKILLS_COMPATIBILITY_RANGE):
        raise ValidationError(
            f"CORE_VERSION '{CORE_VERSION}' fora da faixa '{SKILLS_COMPATIBILITY_RANGE}'.",
            code="VERSION_INCOMPATIBLE",
        )

    skills_dir = resolved_root / "automation" / "skills"
    if not skills_dir.is_dir():
        raise ValidationError(
            f"Diretório de skills ausente: {skills_dir}",
            code="VERSION_INCOMPATIBLE",
        )

    checked = [_check_single_skill(skills_dir, name) for name in AUTHORIZED_PP_SKILLS]

    workspace_checked: str | None = None
    if project_slug is not None:
        slug = validate_project_slug(project_slug)
        ws_dir = resolved_root / "workspaces" / slug
        if not (ws_dir / "config.json").is_file() or not (ws_dir / "business.db").is_file():
            raise ValidationError(
                f"Workspace '{slug}' ausente ou incompleto para checagem de compatibilidade.",
                code="VERSION_INCOMPATIBLE",
                details={"project_slug": slug},
            )
        workspace_checked = slug

    result: dict[str, Any] = {
        "compatible": True,
        "core_version": CORE_VERSION,
        "skills_compatibility_range": SKILLS_COMPATIBILITY_RANGE,
        "workspace_schema_version": WORKSPACE_SCHEMA_VERSION,
        "skills_checked": checked,
    }
    if workspace_checked is not None:
        result["workspace_checked"] = workspace_checked
    return result
