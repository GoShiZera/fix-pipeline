"""Controla o ciclo de vida de uma execução do pipeline (usado pelo /run_pipeline).

    python .claude/hooks/pipeline_estado.py iniciar     -> cria a execução e imprime seu diretório
    python .claude/hooks/pipeline_estado.py status      -> mostra a execução ativa e o status dos testes
    python .claude/hooks/pipeline_estado.py finalizar   -> encerra a execução ativa
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline_comum import carregar_config, dir_pipeline, execucao_ativa, gravar_json, ler_json, raiz_projeto  # noqa: E402


def iniciar() -> None:
    anterior = execucao_ativa()
    if anterior:
        print(f"AVISO: a execução {anterior.name} estava ativa e foi substituída.", file=sys.stderr)
    id_exec = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = dir_pipeline() / "execucoes" / id_exec
    run_dir.mkdir(parents=True, exist_ok=True)
    rel = run_dir.relative_to(raiz_projeto()).as_posix()
    gravar_json(dir_pipeline() / ".ativo", {"id": id_exec, "run_dir": rel,
                                            "inicio": datetime.now().isoformat(timespec="seconds")})
    config = carregar_config()
    print(json.dumps({"id": id_exec, "run_dir": rel,
                      "max_rodadas_critica": config["max_rodadas_critica"]}, ensure_ascii=False))


def status() -> None:
    run_dir = execucao_ativa()
    if not run_dir:
        print(json.dumps({"ativo": False}))
        return
    testes = ler_json(run_dir / "status_testes.json")
    if testes:
        testes = {k: v for k, v in testes.items() if k != "execucoes"}
    print(json.dumps({"ativo": True, "run_dir": run_dir.relative_to(raiz_projeto()).as_posix(),
                      "testes": testes}, ensure_ascii=False))


def finalizar() -> None:
    marcador = dir_pipeline() / ".ativo"
    if marcador.is_file():
        marcador.unlink()
    print("Pipeline finalizado.")


if __name__ == "__main__":
    acoes = {"iniciar": iniciar, "status": status, "finalizar": finalizar}
    if len(sys.argv) != 2 or sys.argv[1] not in acoes:
        print(__doc__)
        sys.exit(1)
    acoes[sys.argv[1]]()
