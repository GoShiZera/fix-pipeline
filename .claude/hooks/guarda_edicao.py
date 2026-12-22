"""Hook PreToolUse: só o agente Engenheiro pode editar código.

Regras:
  * Subagentes que não são o Engenheiro (analista, planejador, critico...) só podem
    escrever dentro de `.pipeline/` (relatórios, planos, críticas). Comandos de shell
    que aparentam modificar arquivos também são bloqueados para eles.
  * Nenhum subagente (nem o Engenheiro) pode alterar a configuração do pipeline em
    `.claude/` — isso impediria que um agente desligasse os próprios hooks.
  * A sessão principal (orquestrador) só é restringida enquanto um pipeline está ativo:
    nesse período ela também não pode editar código fora de `.pipeline/`.
  * Edições do Engenheiro são registradas em `<execução>/edicoes.log`, usado pelo
    portão de testes.

Saída: exit 0 libera; exit 2 bloqueia e devolve a mensagem (stderr) ao agente.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline_comum import (  # noqa: E402
    AGENTE_ENGENHEIRO,
    agente_do_evento,
    caminho_absoluto,
    dir_pipeline,
    esta_dentro,
    execucao_ativa,
    raiz_projeto,
)

FERRAMENTAS_EDICAO = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
FERRAMENTAS_SHELL = {"Bash", "PowerShell"}

# Heurística para comandos de shell que escrevem em disco.
PADROES_ESCRITA_SHELL = [
    r"(?<![0-9&])>>?(?!\s*&)(?!\s*/dev/null)(?!\s*\$null)(?!\s*nul\b)",  # redirecionamento
    r"\bsed\b[^|;&]*\s-i",
    r"\bperl\b[^|;&]*\s-[a-z]*i",
    r"\btee\b",
    r"\b(rm|rmdir|mv|cp|touch|mkdir|truncate|dd|chmod|chown|ln|install|patch|unlink)\b",
    r"\bgit\s+(checkout|switch|apply|am|reset|restore|stash|commit|merge|rebase|cherry-pick|revert|clean|rm|mv|add)\b",
    r"\b(Set-Content|Add-Content|Out-File|New-Item|Remove-Item|Move-Item|Copy-Item|Rename-Item|Clear-Content)\b",
    r"\b(del|erase|copy|move|ren|rename)\s",
    r"\.write_text\(|\.write_bytes\(|open\([^)]*['\"][wax+]",
    r"\b(npm|pnpm|yarn|pip|pip3|uv|poetry|cargo|go)\s+(install|add|remove|uninstall|update|upgrade|get|fmt)\b",
    r"--fix\b|--write\b|\bprettier\b.*-w\b|\bblack\b(?!.*--check)",
]


def bloquear(mensagem: str) -> None:
    print(mensagem, file=sys.stderr)
    sys.exit(2)


def caminhos_alvo(nome: str, entrada: dict) -> list[str]:
    caminhos = [entrada.get("file_path"), entrada.get("notebook_path"), entrada.get("path")]
    return [c for c in caminhos if c]


def shell_escreve(comando: str) -> bool:
    return any(re.search(p, comando, flags=re.IGNORECASE) for p in PADROES_ESCRITA_SHELL)


def registrar_edicao(caminhos: list[str]) -> None:
    run_dir = execucao_ativa()
    if not run_dir:
        return
    raiz = caminho_absoluto(str(raiz_projeto()))
    with (run_dir / "edicoes.log").open("a", encoding="utf-8") as f:
        for c in caminhos:
            try:
                rel = caminho_absoluto(c).relative_to(raiz).as_posix()
            except ValueError:
                rel = c
            f.write(f"{datetime.now().isoformat(timespec='seconds')}\t{rel}\n")


def main() -> None:
    try:
        evento = json.load(sys.stdin)
    except json.JSONDecodeError:
        return  # entrada inesperada: não interfere

    ferramenta = evento.get("tool_name", "")
    entrada = evento.get("tool_input") or {}
    agente = agente_do_evento(evento)  # None = sessão principal
    pasta_pipeline = dir_pipeline()
    pasta_config = raiz_projeto() / ".claude"

    if ferramenta in FERRAMENTAS_EDICAO:
        caminhos = caminhos_alvo(ferramenta, entrada)
        fora_pipeline = [c for c in caminhos if not esta_dentro(c, pasta_pipeline)]

        if agente is not None:
            protegidos = [c for c in caminhos if esta_dentro(c, pasta_config)]
            if protegidos:
                bloquear(
                    f"[guarda_edicao] Agente '{agente}' não pode alterar a configuração do "
                    f"pipeline ({', '.join(protegidos)})."
                )

        if agente == AGENTE_ENGENHEIRO:
            if fora_pipeline:
                registrar_edicao(fora_pipeline)
            return

        if not fora_pipeline:
            return  # relatórios/planos/críticas em .pipeline/ são permitidos

        if agente is None and execucao_ativa() is None:
            return  # sessão principal fora de um pipeline: uso normal

        quem = f"O agente '{agente}'" if agente else "O orquestrador (sessão principal)"
        bloquear(
            f"[guarda_edicao] {quem} não pode editar código: {', '.join(fora_pipeline)}. "
            "Somente o agente Engenheiro altera código. Escreva seus artefatos apenas em "
            "'.pipeline/execucoes/<id>/'."
        )

    if ferramenta in FERRAMENTAS_SHELL and agente not in (None, AGENTE_ENGENHEIRO):
        comando = entrada.get("command", "")
        if shell_escreve(comando):
            bloquear(
                f"[guarda_edicao] O agente '{agente}' só pode executar comandos de leitura "
                f"(o comando parece modificar arquivos): {comando!r}. Para gravar seus "
                "artefatos use a ferramenta Write em '.pipeline/execucoes/<id>/'."
            )


if __name__ == "__main__":
    main()
