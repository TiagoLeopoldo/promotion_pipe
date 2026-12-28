"""Validação e persistência de configuração de projetos."""

from __future__ import annotations

import json
from pathlib import Path

from automation.core.contracts import (
    PROJECT_SLUG_PATTERN,
    ProjectBinding,
    ValidationError,
    WorkspaceMode,
)


def validate_project_slug(project_slug: str) -> str:
    """Valida que project_slug segue estritamente snake_case sem travessia de caminho."""
    if not isinstance(project_slug, str) or not PROJECT_SLUG_PATTERN.fullmatch(project_slug):
        raise ValidationError(
            f"project_slug inválido '{project_slug}': esperado padrão snake_case (^[a-z0-9]+(?:_[a-z0-9]+)*$)."
        )
    return project_slug


def parse_workspace_mode(mode: str, allow_active: bool = False) -> WorkspaceMode:
    """Converte string para WorkspaceMode; init-workspace aceita apenas 'zero' ou 'existing_readonly'."""
    try:
        parsed = WorkspaceMode(mode)
    except ValueError as exc:
        raise ValidationError(
            f"Modo de workspace inválido '{mode}': permitidos apenas 'zero' e 'existing_readonly'."
        ) from exc
    if parsed == WorkspaceMode.EXISTING_ACTIVE and not allow_active:
        raise ValidationError(
            "Modo 'existing_active' não é permitido na inicialização; use 'existing_readonly' e transicione após auditoria aprovada."
        )
    return parsed


def load_project_config(config_path: Path) -> ProjectBinding:
    """Carrega e valida config.json de um workspace."""
    if not config_path.exists():
        raise ValidationError(f"Arquivo de configuração ausente: {config_path}")
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"config.json inválido em {config_path}: {exc}") from exc
    return ProjectBinding.from_dict(data)


def save_project_config(config_path: Path, binding: ProjectBinding) -> None:
    """Grava config.json formatado em UTF-8 com quebra de linha LF."""
    content = json.dumps(binding.to_dict(), indent=2, ensure_ascii=False) + "\n"
    config_path.write_text(content, encoding="utf-8", newline="\n")
