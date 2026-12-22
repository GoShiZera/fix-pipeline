"""Utilitários compartilhados pelos hooks e scripts do pipeline de correção.

Estado do pipeline (tudo dentro de `.pipeline/`, na raiz do projeto):
    .pipeline/.ativo                       -> JSON com a execução em andamento
    .pipeline/execucoes/<id>/              -> artefatos de uma execução
        pedido.md                          -> relato original do usuário
        idioma.txt                         -> idioma do usuário (idioma da entrega final)
        relatorio_analise.md               -> Analista
        plano_vN.md / critica_vN.md        -> Planejador / Crítico
        modo_engenheiro.txt                -> "codigo" ou "prompt"
        log_engenheiro.md | prompt_engenheiro.md
        edicoes.log                        -> arquivos editados pelo Engenheiro (gravado pelo hook)
        status_testes.json                 -> resultado do portão de testes
"""
from __future__ import annotations

import json
import os
import sys
import unicodedata
from pathlib import Path

# O Claude Code troca JSON/mensagens em UTF-8; no Windows o padrão seria cp1252.
for _fluxo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _fluxo.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

AGENTE_ENGENHEIRO = "engenheiro"

CONFIG_PADRAO = {
    # Comando de testes explícito. Se nulo, o comando é detectado automaticamente.
    "comando_testes": None,
    # Se nenhum teste for encontrado, a entrega é bloqueada (fail-closed) a menos que isto seja true.
    "permitir_sem_testes": False,
    # Quantas vezes o portão devolve o Engenheiro ao trabalho antes de encerrar como falha.
    "max_tentativas_testes": 5,
    # Rodadas Planejador <-> Crítico antes de desistir.
    "max_rodadas_critica": 3,
    # Tempo máximo (s) de cada comando de teste.
    "timeout_testes_seg": 900,
}


def raiz_projeto() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return Path(env).resolve()
    # .claude/hooks/<arquivo>.py -> raiz
    return Path(__file__).resolve().parents[2]


def dir_pipeline() -> Path:
    return raiz_projeto() / ".pipeline"


def carregar_config() -> dict:
    config = dict(CONFIG_PADRAO)
    arquivo = raiz_projeto() / ".claude" / "pipeline.json"
    if arquivo.is_file():
        try:
            config.update(json.loads(arquivo.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            pass
    env_cmd = os.environ.get("PIPELINE_TEST_CMD")
    if env_cmd:
        config["comando_testes"] = env_cmd
    return config


def normalizar_agente(nome: str | None) -> str | None:
    """'Crítico', 'plugin:critico', 'CRITICO' -> 'critico'."""
    if not nome:
        return None
    nome = nome.split(":")[-1].strip().lower()
    nome = unicodedata.normalize("NFKD", nome)
    return "".join(c for c in nome if not unicodedata.combining(c))


def agente_do_evento(evento: dict) -> str | None:
    return normalizar_agente(evento.get("agent_type") or evento.get("subagent_type"))


def execucao_ativa() -> Path | None:
    """Diretório da execução em andamento, ou None se não houver pipeline ativo."""
    marcador = dir_pipeline() / ".ativo"
    if not marcador.is_file():
        return None
    try:
        dados = json.loads(marcador.read_text(encoding="utf-8"))
        run_dir = raiz_projeto() / dados["run_dir"]
    except (OSError, json.JSONDecodeError, KeyError):
        return None
    return run_dir if run_dir.is_dir() else None


def caminho_absoluto(caminho: str) -> Path:
    p = Path(caminho)
    if not p.is_absolute():
        p = raiz_projeto() / p
    return Path(os.path.normcase(os.path.abspath(p)))


def esta_dentro(caminho: str, base: Path) -> bool:
    alvo = caminho_absoluto(caminho)
    base = Path(os.path.normcase(os.path.abspath(base)))
    return alvo == base or base in alvo.parents


def ler_json(caminho: Path, padrao=None):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return padrao


def gravar_json(caminho: Path, dados) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
