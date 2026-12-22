"""Executa TODOS os testes do projeto e informa se passaram.

Uso direto (o Engenheiro roda isto antes de entregar):
    python .claude/hooks/rodar_testes.py

Comando de testes:
  1. `comando_testes` em .claude/pipeline.json, ou variável PIPELINE_TEST_CMD; senão
  2. detecção automática de todas as suítes presentes (pytest, npm, go, cargo,
     maven, gradle, dotnet). Todas as detectadas são executadas.

Saída: código 0 se tudo passou, 1 caso contrário.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline_comum import carregar_config, raiz_projeto  # noqa: E402

IGNORAR_DIRS = {".git", ".pipeline", ".claude", "node_modules", ".venv", "venv", "env",
                "__pycache__", "dist", "build", "target", ".tox", ".mypy_cache"}
PYTEST_SEM_TESTES = 5  # código de saída do pytest quando nada é coletado


def _tem_testes_python(raiz: Path) -> bool:
    for marcador in ("pytest.ini", "conftest.py", "tox.ini"):
        if (raiz / marcador).is_file():
            return True
    for cfg, chave in (("pyproject.toml", "[tool.pytest"), ("setup.cfg", "[tool:pytest]")):
        arq = raiz / cfg
        if arq.is_file() and chave in arq.read_text(encoding="utf-8", errors="ignore"):
            return True
    for pasta, dirs, arquivos in os.walk(raiz):
        dirs[:] = [d for d in dirs if d not in IGNORAR_DIRS and not d.startswith(".")]
        if any(a.startswith("test_") and a.endswith(".py") or a.endswith("_test.py") for a in arquivos):
            return True
    return False


def detectar_comandos(raiz: Path) -> list[str]:
    comandos: list[str] = []
    pkg = raiz / "package.json"
    if pkg.is_file():
        try:
            teste = json.loads(pkg.read_text(encoding="utf-8")).get("scripts", {}).get("test", "")
        except json.JSONDecodeError:
            teste = ""
        if teste and "no test specified" not in teste:
            comandos.append("npm test --silent")
    if _tem_testes_python(raiz):
        comandos.append(f'"{sys.executable}" -m pytest -q')
    if (raiz / "go.mod").is_file():
        comandos.append("go test ./...")
    if (raiz / "Cargo.toml").is_file():
        comandos.append("cargo test")
    if (raiz / "pom.xml").is_file():
        comandos.append("mvn -q test")
    if (raiz / "build.gradle").is_file() or (raiz / "build.gradle.kts").is_file():
        wrapper = "gradlew.bat" if os.name == "nt" else "./gradlew"
        comandos.append(f"{wrapper} test" if (raiz / wrapper.lstrip("./")).is_file() else "gradle test")
    if any(raiz.glob("*.sln")) or any(raiz.glob("*.csproj")):
        comandos.append("dotnet test")
    return comandos


def rodar_testes() -> dict:
    """Retorna {'resultado': 'passou'|'falhou'|'sem_testes', 'execucoes': [...]}."""
    config = carregar_config()
    raiz = raiz_projeto()
    comandos = [config["comando_testes"]] if config.get("comando_testes") else detectar_comandos(raiz)

    if not comandos:
        return {"resultado": "sem_testes", "execucoes": [],
                "permitido": bool(config.get("permitir_sem_testes"))}

    execucoes = []
    for cmd in comandos:
        try:
            proc = subprocess.run(cmd, shell=True, cwd=raiz, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace",
                                  timeout=config["timeout_testes_seg"])
            codigo, saida = proc.returncode, (proc.stdout or "") + (proc.stderr or "")
        except subprocess.TimeoutExpired:
            codigo, saida = -1, f"Tempo limite de {config['timeout_testes_seg']}s excedido."
        if codigo == PYTEST_SEM_TESTES and "pytest" in cmd:
            status = "sem_testes"
        else:
            status = "passou" if codigo == 0 else "falhou"
        execucoes.append({"comando": cmd, "codigo": codigo, "status": status,
                          "saida_final": saida[-4000:]})

    if any(e["status"] == "falhou" for e in execucoes):
        resultado = "falhou"
    elif all(e["status"] == "sem_testes" for e in execucoes):
        resultado = "sem_testes"
    else:
        resultado = "passou"
    return {"resultado": resultado, "execucoes": execucoes,
            "permitido": resultado == "passou" or
                         (resultado == "sem_testes" and bool(config.get("permitir_sem_testes")))}


def resumo(res: dict) -> str:
    linhas = [f"Resultado geral: {res['resultado'].upper()}"]
    if res["resultado"] == "sem_testes" and not res["execucoes"]:
        linhas.append("Nenhuma suíte de testes detectada. Configure 'comando_testes' em "
                      ".claude/pipeline.json ou crie testes.")
    for e in res["execucoes"]:
        linhas.append(f"\n$ {e['comando']}  -> {e['status']} (código {e['codigo']})")
        if e["status"] != "passou":
            linhas.append(e["saida_final"])
    return "\n".join(linhas)


if __name__ == "__main__":
    r = rodar_testes()
    print(resumo(r))
    sys.exit(0 if r["permitido"] else 1)
