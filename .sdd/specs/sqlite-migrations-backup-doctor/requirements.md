# Documento de Requisitos

## Introdução
Esta especificação incremental (*delta spec*) define os requisitos de migrações SQLite versionadas, configuração segura de concorrência, backup e restauração consistentes de workspace, diagnóstico operacional somente leitura (`doctor`) e log estruturado JSON com `correlation_id` (`sqlite-migrations-backup-doctor`, P1). O objetivo é garantir evolução segura de schema para workspaces novos e legados (`PRAGMA user_version = 0`), proteção contra perda ou corrupção de dados em backups/restaurações e observabilidade determinística de ambiente na VM do Meta Muse, mantendo o núcleo 100% em Python 3.12 Standard Library e preservando integralmente as especificações históricas homologadas e os invariantes de segurança `RN-SEC-01` a `RN-SEC-06`.

## Requisitos

### Requirement 1: Migrações SQLite Versionadas, Transacionais e Idempotentes
**Objective:** Como operador e mantenedor do `promotion_pipe`, quero migrações de schema SQLite versionadas e transacionais com suporte a bancos legados, para evoluir a estrutura de `business.db` sem perda de dados e bloquear versões incompatíveis.

#### Acceptance Criteria
1. The Motor de Migrações SQLite shall utilizar `PRAGMA user_version` para rastrear a versão do schema de `business.db` por meio de um registro ordenado de migrações.
2. When um workspace legado sem versionamento (`PRAGMA user_version = 0`) é aberto ou migrado, the Motor de Migrações SQLite shall promover o banco de forma segura e idempotente para a versão baseline (`v1`) sem perder registros existentes (incluindo `content_pieces`, `product_dossiers`, `publishing_queue`, `audit_log`, `consent`, `strategy_dimensions`, métricas e relatórios).
3. When uma ou mais migrações pendentes são aplicadas, the Motor de Migrações SQLite shall executar cada migração de forma transacional e idempotente, revertendo alterações parciais em caso de falha para não deixar o banco em estado corrompido pela metade.
4. If `business.db` possuir `PRAGMA user_version` maior do que a versão máxima suportada pelo núcleo atual, then the Motor de Migrações SQLite shall recusar explicitamente a operação e retornar erro determinístico antes de modificar dados.
5. While o núcleo consulta a compatibilidade do workspace (`check-compatibility`), the Sistema de Versionamento shall manter a compatibilidade com os contratos existentes de `WORKSPACE_SCHEMA_VERSION` sem quebrar consumidores e testes homologados.

### Requirement 2: Concorrência e Configuração Segura de Conexão SQLite
**Objective:** Como operador da VM Meta Muse, quero configuração explícita de tempo de espera e modo de journal nas conexões SQLite, para reduzir falhas por contenção de escrita/leitura e garantir leitura consistente em coletores somente leitura.

#### Acceptance Criteria
1. When uma conexão SQLite é aberta pelo núcleo para leitura ou escrita em `business.db`, the Gerenciador de Conexão SQLite shall configurar explicitamente `busy_timeout` com valor positivo determinístico.
2. The Gerenciador de Conexão SQLite shall aplicar uma política explícita de modo de journal compatível tanto com escritas concorrentes quanto com leituras somente leitura (`URI ?mode=ro`) na VM do Meta Muse e em ambientes WSL/Linux.
3. While um leitor somente leitura acessa `business.db`, the Sistema de Leitura shall operar sem criar arquivos de bloqueio indevidos ou falhar por incompatibilidade de modo de journal.

### Requirement 3: Backup Consistente e Confinado de Workspace
**Objective:** Como operador do Meta Muse, quero gerar backups consistentes e verificáveis de um workspace completo, para proteger `business.db` e `config.json` contra falhas operacionais sem risco de cópia inconsistente ou escape de diretório.

#### Acceptance Criteria
1. When um backup de workspace é solicitado, the Gerenciador de Backup shall copiar `business.db` utilizando exclusivamente a API nativa de backup online do SQLite (`sqlite3.Connection.backup`), nunca por cópia bruta de arquivo possivelmente aberto.
2. When o backup de workspace é gerado, the Gerenciador de Backup shall incluir `config.json` (quando presente no workspace) e gravar um manifesto de backup contendo metadados da operação e hashes SHA-256 dos artefatos incluídos.
3. If o diretório de destino do backup coincidir com `--root-dir`, tentar escrever em zonas protegidas (`automation/`, `.git/`, `.sdd/`, `tests/`, `workspaces/`), posicionar o backup dentro do próprio workspace de origem, ou se qualquer caminho envolvido contiver *path traversal* (`..`) ou *symlink* escapando dos limites permitidos, then the Gerenciador de Backup shall bloquear a operação antes de qualquer escrita.
4. The Gerenciador de Backup shall retornar um relatório JSON estruturado contendo o identificador/caminho do backup, hashes registrados e resumo da operação.

### Requirement 4: Restauração Segura com Dry-Run, Pré-Backup e Rollback
**Objective:** Como operador do Meta Muse, quero restaurar um workspace a partir de um backup validado com simulação prévia e reversão automática em falha, para evitar sobrescrita acidental ou corrupção do estado ativo.

#### Acceptance Criteria
1. When uma restauração de workspace é solicitada, the Gerenciador de Restauração shall validar o manifesto de backup, verificar os hashes SHA-256 de todos os artefatos e executar `PRAGMA integrity_check` no banco de backup antes de alterar o workspace de destino.
2. Where a opção `--dry-run` é informada, the Gerenciador de Restauração shall executar todas as validações de integridade, confinamento e compatibilidade e retornar o plano previsto em JSON estruturado sem modificar o workspace de destino.
3. When a restauração efetiva é iniciada sobre um workspace existente, the Gerenciador de Restauração shall criar automaticamente um backup de segurança do estado atual antes de sobrescrever `business.db` ou `config.json`.
4. If ocorrer qualquer falha durante a validação final pós-cópia (`PRAGMA integrity_check`) ou substituição dos arquivos, then the Gerenciador de Restauração shall executar rollback automático restaurando integralmente o estado anterior a partir do backup de segurança.
5. If o caminho de origem do backup ou do workspace de destino violar regras de confinamento (`..`, *symlink* escapando dos limites ou zona protegida), then the Gerenciador de Restauração shall bloquear a operação imediatamente antes de qualquer escrita.

### Requirement 5: Diagnóstico Somente Leitura `doctor`
**Objective:** Como operador ou agente de suporte, quero um comando único de diagnóstico somente leitura em JSON estruturado, para inspecionar saúde do runtime, integridade do núcleo, compatibilidade e estado dos workspaces sem alterar dados.

#### Acceptance Criteria
1. When o subcomando `doctor` é executado, the Módulo de Diagnóstico shall operar de forma estritamente somente leitura, sem criar, migrar ou modificar arquivos em `automation/` ou `workspaces/`.
2. The Módulo de Diagnóstico shall retornar um relatório JSON estruturado contendo: versão do Python e versão do núcleo, resultado de `verify-integrity` (`RN-SEC-01`), resultado de `check-compatibility` e status de redação/segurança.
3. When workspaces existem no diretório de workspaces configurado, the Módulo de Diagnóstico shall inspecionar cada workspace reportando `PRAGMA user_version`, resultado de `PRAGMA integrity_check`, consistência básica de `config.json` e presença de tabelas esperadas/opcionais.
4. The Módulo de Diagnóstico shall verificar a disponibilidade de ferramentas opcionais do runtime (como `ffmpeg` e `ffprobe`) em campo estritamente informativo, sem falhar o diagnóstico quando essas ferramentas estiverem ausentes.

### Requirement 6: Rastreabilidade Operacional e Saída Segura
**Objective:** Como responsável pela segurança e observabilidade, quero logs estruturados com `correlation_id` e redação automática de segredos, para rastrear operações de migração, backup, restauração e `doctor` sem vazar dados sensíveis.

#### Acceptance Criteria
1. The Núcleo do Sistema shall fornecer um helper minimalista de log estruturado em JSON com suporte a `correlation_id`, propagável nas operações de migração, backup, restauração e `doctor` sem exigir refatoração dos motores existentes.
2. The Helper de Log Estruturado e o Módulo de Diagnóstico shall reutilizar o mecanismo de redação de segredos do núcleo para impedir exposição de tokens, chaves, links de afiliado crus, IDs numéricos sensíveis ou caminhos internos desnecessários fora do diagnóstico autorizado.

### Requirement 7: Conformidade Arquitetural, Segurança e Limites de Escopo
**Objective:** Como mantenedor do repositório, quero que todas as adições desta especificação passem pelos portões estáticos, invariantes de segurança e fronteiras de escopo, para manter o CI verde e proteger dados reais e especificações históricas.

#### Acceptance Criteria
1. The Núcleo em `automation/core/` shall utilizar exclusivamente a Python 3.12 Standard Library, mantendo o teste estático via AST sem violações e sem exigir `pip install` na VM do Meta Muse.
2. The Diretório `automation/` shall conter zero placeholders (`TODO`, `TBD`, `FIXME`, `{{...}}`, `<preencher>`) e o repositório rastreado deverá conter zero segredos fora da allowlist de testes.
3. The Sistema de Segurança shall preservar integralmente os invariantes `RN-SEC-01` a `RN-SEC-06`, sem realizar escritas externas, criar tags Git ou publicar releases.
4. The Especificação e sua futura implementação shall manter intactos o diretório `workspaces/` real, `AGENTS.md`, `LICENSE`, `pyproject.toml`, `requirements-dev.txt`, `.github/workflows/ci.yml` e todas as especificações históricas homologadas, sem incluir nomes reais de contas, marcas ou produtos, e atualizando `automation/manifest.sha256` para refletir todos os arquivos sob `automation/`.
