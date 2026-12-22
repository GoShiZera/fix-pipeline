# fix-pipeline

Pipeline de correção de bugs com 4 agentes do Claude Code, acionado por `/run_pipeline`.

```
/run_pipeline <relato do bug>
      │
      ▼
 Analista ──► relatorio_analise.md   (skill relatorio-bug: Problema / Causa / Risco)
      │
      ▼
 Planejador ──► plano_vN.md ──► Crítico ──► critica_vN.md
      ▲                            │
      └──── REPROVADO (feedback) ──┘   (até max_rodadas_critica)
                                   │ APROVADO
                                   ▼
                              Engenheiro
                 ┌─────────────────┴──────────────────┐
           modo codigo (padrão)                 modo prompt
     altera código, roda testes,          prompt_engenheiro.md
     log_engenheiro.md + registrar_alteracoes   (sem log, sem alterar código)
                 │
                 ▼
      Portão de testes (hook): entrega só com todos os testes passando
```

Os artefatos de cada execução ficam em `.pipeline/execucoes/<id>/`.

## Estrutura

| Caminho | Função |
|---|---|
| `.claude/agents/` | Analista, Planejador, Crítico, Engenheiro |
| `.claude/commands/run_pipeline.md` | Comando que orquestra o fluxo |
| `.claude/skills/relatorio-bug/SKILL.md` | Formato padronizado dos relatórios |
| `.claude/hooks/guarda_edicao.py` | Hook 1 (PreToolUse): só o Engenheiro edita código |
| `.claude/hooks/portao_testes.py` | Hook 2 (SubagentStop): roda todos os testes antes da entrega |
| `.claude/hooks/rodar_testes.py` | Detecta e executa as suítes de teste do projeto |
| `.claude/pipeline.json` | Configuração (comando de testes, limites) |
| `mcp_server/` | Servidor MCP `registros` (SQLite local por padrão; PostgreSQL opcional) |
| `tests/` | Testes do próprio pipeline (hooks e bancos); não precisam ser copiados |

Gerados durante o uso (não fazem parte do repositório): `.pipeline/` (artefatos de cada execução)
e `pipeline_registros/` (banco de registros).

## Requisitos

- [Claude Code](https://claude.com/claude-code)
- Python 3.10+ disponível como `python` ou `python3`
- Windows, macOS ou Linux

## Instalação

1. Clone este repositório e copie para a raiz do projeto que será corrigido:
   ```
   git clone <url-deste-repositorio> fix-pipeline
   cp -r fix-pipeline/.claude fix-pipeline/.mcp.json fix-pipeline/mcp_server <seu-projeto>/
   ```
   Se o projeto já tiver `.claude/settings.json` ou `.mcp.json`, mescle o conteúdo em vez de sobrescrever.
2. Instale a dependência do MCP: `pip install -r mcp_server/requirements.txt` (funciona com `mcp` 1.x e 2.x).
3. Pronto: o banco local é criado sozinho no primeiro registro. Para conferir: `python mcp_server/server.py --testar`
4. Se a detecção automática de testes não servir, defina `comando_testes` em `.claude/pipeline.json`.
5. Adicione `.pipeline/` ao `.gitignore` do seu projeto.
6. Abra o Claude Code no projeto e aprove o servidor MCP `registros` quando solicitado (ou em `/mcp`).

> No macOS/Linux sem o comando `python`, troque `"command": "python"` por `"command": "python3"` no `.mcp.json`.
> Os hooks já procuram `python` e, na falta dele, `python3`.

## Uso

```
/run_pipeline O total do carrinho fica negativo quando aplico dois cupons
/run_pipeline O login falha com e-mail em maiúsculas. Apenas gere o prompt, não altere o código.
/run_pipeline The cart total goes negative with two coupons. Just give me the prompt.
```

**Idioma:** a entrega final (relatório de log ou prompt do Engenheiro, registro no banco e a
mensagem final) sai no mesmo idioma em que o bug foi relatado. Código, stack traces e mensagens de
erro colados no relato não contam para essa detecção. Os artefatos intermediários (análise, planos e
críticas) são internos e ficam em português.

## Registros de alterações

Por padrão os registros ficam num banco **SQLite dentro do projeto**, sem servidor nem configuração:

```
pipeline_registros/
├── registros.db    # banco (tabela registros: id, problema, causa, risco, solucao, data)
└── REGISTROS.md    # cópia legível, regenerada a cada novo registro
```

Para revisar:
- abra `pipeline_registros/REGISTROS.md` (índice + Problema / Causa / Risco / Solução de cada registro);
- peça ao Claude, por exemplo: "liste as alterações de dezembro sobre login" (usa `listar_alteracoes`);
- ou abra `registros.db` em qualquer visualizador de SQLite (ex.: DB Browser for SQLite, extensão SQLite do VS Code).

Se quiser versionar o histórico junto com o código, faça commit da pasta `pipeline_registros/`
(o `REGISTROS.md` aparece nos diffs de PR).

| Variável | Efeito |
|---|---|
| `REGISTROS_BANCO` | `local` (padrão) ou `postgres` |
| `REGISTROS_ARQUIVO` | Outro caminho para o `.db` local (relativo à raiz do projeto ou absoluto) |
| `DATABASE_URL` | URL do PostgreSQL, usada só com `REGISTROS_BANCO=postgres` (requer `pip install "psycopg[binary]"`) |

## Ferramentas MCP

- `registrar_alteracoes(problema, causa, risco, solucao, data?)` → insere em `registros`.
- `listar_alteracoes(id?, termo?, problema?, causa?, risco?, solucao?, data_inicio?, data_fim?, limite=20, ordem="desc")`
  → consulta com filtros combinados; o modelo traduz o pedido em linguagem natural para os filtros.
  No banco local a busca de texto ignora maiúsculas e acentos ("solucao" encontra "Solução").

## Desenvolvimento

Para rodar os testes do próprio pipeline neste repositório:

```
pip install -r mcp_server/requirements.txt pytest
python -m pytest
```

## Licença

[MIT](LICENSE)
