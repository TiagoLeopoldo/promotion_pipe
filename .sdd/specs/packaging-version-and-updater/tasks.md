# Plano de Implementação (TDD) — `packaging-version-and-updater`

## Visão Geral de Execução
Este plano segue ordem estrita de **TDD** (inspeção de contratos → testes vermelhos → implementação mínima e limpa → integração na CLI → empacotamento e documentação → regeneração do manifesto de `35` ficheiros e portões finais), preservando intactos os invariantes `RN-SEC-01` a `RN-SEC-06`, as 6 pastas `automation/skills/pp_*/`, `workspaces/`, `AGENTS.md` e todas as especificações históricas homologadas.

---

- [ ] 1. Inspeção prévia e base de testes de versionamento e empacotamento (TDD — Red)
- [x] 1.1 Inspecionar contratos existentes de CLI, integridade e armazenamento
  - Ler `_dispatch` e tratamento de exceções em `automation/core/cli.py`, assinaturas de `verify_integrity` em `automation/core/integrity.py` e cabeçalho de `automation/core/state_store.py` antes de criar testes ou código.
  - Confirmar códigos de saída determinísticos (`exit_code` `1` para `ValidationError`, `2` para `IntegrityError`, `3` para `PathTraversalError` / `SecurityError`).
  - _Requirements: 2.1, 2.3, 4.1, 4.4_

- [x] 1.2 Escrever suíte de testes de versionamento, compatibilidade e empacotamento (Red)
  - Criar `tests/test_versioning_and_packaging.py` usando `tomllib` (stdlib) para validar paridade estrita entre `pyproject.toml [project].version`, `CORE_VERSION` e `automation.core.__version__` (`0.1.0`).
  - Validar paridade entre `pyproject.toml [project.optional-dependencies].dev` e `requirements-dev.txt`, presença de `LICENSE` proprietária (`Copyright (c) 2026 Tiago de Noronha Leopoldo. All Rights Reserved.`), `CHANGELOG.md` (`[0.1.0]`) e ausência de `CONTRIBUTING.md`.
  - Cobrir consulta `version` e `check-compatibility` (caso positivo no repositório real e caso negativo com `min_core_version` / `core_version_range` incompatível em `tmp_path`, além de validação de schema de workspace).
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3, 2.4, 3.1_

- [ ] 2. Implementar fonte única de versão, empacotamento e licença (TDD — Green)
- [x] 2.1 Implementar módulo de versionamento e compatibilidade em stdlib pura
  - Criar `automation/core/versioning.py` exclusivamente com Python 3.12 Standard Library (sem `PyYAML` e sem `importlib.metadata`), definindo `CORE_VERSION = "0.1.0"`, `SKILLS_COMPATIBILITY_RANGE = ">=0.1.0,<0.2.0"`, `WORKSPACE_SCHEMA_VERSION = "1.0.0"` e `AUTHORIZED_PP_SKILLS`.
  - Implementar parser mínimo de `skill.yaml`, validação SemVer, `get_version_info` e `check_compatibility` (validando as 6 skills `pp_*`, exclusividade de `include_in_prompt: true` em `pp_orchestrator`, campos opcionais `min_core_version` / `core_version_range` e compatibilidade de workspace).
  - Reexportar `__version__` em `automation/core/__init__.py` e `WORKSPACE_SCHEMA_VERSION` em `automation/core/state_store.py` sem duplicar constantes.
  - _Requirements: 2.1, 2.2, 2.4, 6.1_

- [x] 2.2 (P) Criar `LICENSE` proprietária e `pyproject.toml` PEP 621
  - Criar `LICENSE` na raiz com texto proprietário `Copyright (c) 2026 Tiago de Noronha Leopoldo. All Rights Reserved.` sem criar `CONTRIBUTING.md`.
  - Criar `pyproject.toml` com `requires-python = ">=3.12"`, `version = "0.1.0"`, `dependencies = []`, `license = { file = "LICENSE" }`, classifier `"License :: Other/Proprietary License"`, `[project.optional-dependencies] dev` alinhado com `requirements-dev.txt` e `[tool.setuptools.packages.find]` com `include = ["automation*"]`.
  - _Requirements: 1.1, 1.2, 1.3, 1.4_

- [ ] 3. Suíte de testes do atualizador seguro de skills `pp_*` (TDD — Red)
- [x] 3.1 Escrever testes unitários e de segurança do atualizador e rollback
  - Criar `tests/test_skills_updater.py` cobrindo instalação limpa (`created` das 6 skills), atualização incremental (`updated`), idempotência (`unchanged` sem criação de backup redundante) e `--dry-run` sem efeitos colaterais no destino.
  - Validar isolamento estrito (`RN-SEC-06`): skills legadas ou de terceiros no destino permanecem intactas tanto em `sync-skills` como em `rollback-skills`.
  - Validar bloqueios de segurança: `--target-skills-dir` ou `--backup-dir` coincidindo com `--root-dir`, dentro de zonas protegidas (`automation/`, `.git/`, `.sdd/`, `tests/`, `workspaces/`), sobreposição entre destino e backup, segmentos `..` e `is_symlink()` escapando dos limites na origem, no destino ou no backup.
  - Cobrir falha simulada via gancho `on_before_replace` tanto em instalação limpa (`existed=False`, removendo pastas recém-criadas) quanto em atualização sobre estado anterior (`existed=True`, restaurando conteúdo original), além de falha simulada na pós-validação de integridade e rejeição de `backup_manifest.json` com chaves fora de `AUTHORIZED_PP_SKILLS` ou com separadores/`..` em `rollback_skills`.
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 5.1, 5.2, 5.3, 5.4_

- [ ] 4. Implementar atualizador seguro e integrar subcomandos na CLI (TDD — Green)
- [x] 4.1 Implementar `automation/core/skills_updater.py` com backup, isolamento e rollback automático
  - Executar `verify_integrity` antes e depois da sincronização e `check_compatibility` antes de copiar.
  - Permitir `--target-skills-dir` e `--backup-dir` legítimos fora de `--root-dir`, usando `<target_skills_dir.parent>/.pp_skills_backups` como padrão quando `--backup-dir` for omitido, bloqueando zonas protegidas, sobreposições, `..` e *symlinks* recursivamente.
  - Comparar arquivos por SHA-256 normalizado (`\n`) para classificar `created`, `updated` e `unchanged`, gravar `backup_manifest.json` (`existed: true/false`, timestamp UTC e `core_version`), suportar `--dry-run`, gancho `on_before_replace` e rollback automático/explícito preservando `RN-SEC-06`.
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 5.1, 5.2, 5.3, 5.4, 6.1_

- [x] 4.2 Integrar subcomandos `version`, `check-compatibility`, `sync-skills` e `rollback-skills` na CLI
  - Atualizar `automation/core/cli.py` adicionando os 4 subcomandos com exemplos literais em `--help`, saída JSON determinística e gate `verify_integrity` coerente com os códigos de saída existentes.
  - Validar testes de CLI em `tests/test_versioning_and_packaging.py` e `tests/test_skills_updater.py` passando em verde.
  - _Requirements: 2.3, 2.4, 4.1, 4.7, 4.8_

- [x] 5. Documentação, manifesto de integridade e portões finais de qualidade
- [x] 5.1 (P) Criar `CHANGELOG.md` e atualizar `README.md`
  - Criar `CHANGELOG.md` no padrão *Keep a Changelog* documentando até a versão `[0.1.0]`.
  - Atualizar `README.md` substituindo a cópia manual de pastas na VM pelo comando `sync-skills`, documentando versionamento semântico, processo de release manual (sem tags/releases automáticas), rollback explícito via `rollback-skills`, e removendo a menção literal fixa a `33` ficheiros.
  - _Requirements: 3.1, 3.2, 3.3, 6.4_

- [x] 5.2 (P) Atualizar portões de qualidade se necessário e regenerar `automation/manifest.sha256`
  - Verificar `tests/test_quality_gates.py` garantindo paridade de `requirements-dev.txt`, AST stdlib-only, zero placeholders em `automation/` e zero segredos fora da allowlist.
  - Regenerar `automation/manifest.sha256` via `python3 -m automation.core.cli --root-dir . build-manifest` e validar `verify-integrity` confirmando exatamente `35` arquivos protegidos.
  - _Requirements: 6.1, 6.2, 6.3_

- [x] 5.3 Executar verificação completa da suíte, cobertura e preservação de escopo
  - Executar `python3 -m compileall -q automation tests`, `.venv/bin/python -m pytest -v --cov=automation.core --cov-report=term-missing`, `tests/test_quality_gates.py`, `tests/test_skills_conformity.py` e `verify-integrity`.
  - Confirmar intactos: as 6 pastas `automation/skills/pp_*/`, `integrity.py`, `security_guard.py`, `contracts.py`, `requirements-dev.txt`, `.github/workflows/ci.yml`, `workspaces/`, `AGENTS.md` e todas as especificações históricas homologadas, sem criar tags Git nem executar escritas externas.
  - _Requirements: 1.4, 3.3, 5.4, 6.1, 6.2, 6.3, 6.4_
