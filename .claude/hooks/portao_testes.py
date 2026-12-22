"""Hook SubagentStop: portão de testes do Engenheiro.

Quando o Engenheiro tenta encerrar, TODOS os testes do projeto são executados.
  * Todos passaram          -> encerramento liberado; status "passou".
  * Algum falhou            -> encerramento BLOQUEADO (exit 2): o Engenheiro recebe a saída
                               dos testes e continua trabalhando.
  * Falhou `max_tentativas_testes` vezes seguidas -> o Engenheiro é liberado para evitar
                               laço infinito, mas o status fica "falhou" e o orquestrador
                               NÃO faz a entrega.
  * Modo "prompt" sem nenhuma edição de código -> testes não se aplicam (nada mudou).

O resultado é gravado em `<execução>/status_testes.json`, lido pelo /run_pipeline.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline_comum import (  # noqa: E402
    AGENTE_ENGENHEIRO,
    agente_do_evento,
    carregar_config,
    dir_pipeline,
    execucao_ativa,
    gravar_json,
    ler_json,
)
from rodar_testes import resumo, rodar_testes  # noqa: E402


def main() -> None:
    try:
        evento = json.load(sys.stdin)
    except json.JSONDecodeError:
        return
    if agente_do_evento(evento) != AGENTE_ENGENHEIRO:
        return  # o portão só vale para o Engenheiro

    config = carregar_config()
    run_dir = execucao_ativa()
    pasta_estado = run_dir or dir_pipeline()
    arq_status = pasta_estado / "status_testes.json"
    agora = datetime.now().isoformat(timespec="seconds")

    if run_dir:
        modo_arq = run_dir / "modo_engenheiro.txt"
        modo = modo_arq.read_text(encoding="utf-8").strip().lower() if modo_arq.is_file() else ""
        editou = (run_dir / "edicoes.log").is_file()
        if modo == "prompt" and not editou:
            gravar_json(arq_status, {"resultado": "nao_aplicavel", "permitido": True,
                                     "motivo": "Modo prompt: nenhum código foi alterado.",
                                     "data": agora})
            return

    anterior = ler_json(arq_status, {}) or {}
    res = rodar_testes()
    tentativas = 0 if res["permitido"] else int(anterior.get("tentativas_falhas", 0)) + 1
    res.update({"data": agora, "tentativas_falhas": tentativas})

    if res["permitido"]:
        gravar_json(arq_status, res)
        return

    limite = int(config["max_tentativas_testes"])
    if tentativas >= limite:
        res["esgotado"] = True
        gravar_json(arq_status, res)
        return  # libera o agente, mas a entrega fica bloqueada pelo status "falhou"

    gravar_json(arq_status, res)
    print(
        f"[portao_testes] Entrega bloqueada: os testes não passaram "
        f"(tentativa {tentativas}/{limite}). Corrija o código e tente encerrar novamente. "
        f"Não altere nem desative testes para forçar a aprovação.\n\n{resumo(res)}",
        file=sys.stderr,
    )
    sys.exit(2)


if __name__ == "__main__":
    main()
