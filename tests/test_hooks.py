"""Testes dos hooks, executando os scripts como o Claude Code executa (JSON no stdin)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[1] / ".claude" / "hooks"


def rodar_hook(script: str, evento: dict, projeto: Path):
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(projeto)}
    env.pop("PIPELINE_TEST_CMD", None)
    return subprocess.run([sys.executable, str(HOOKS / script)], input=json.dumps(evento),
                          capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)


def evento_edicao(projeto: Path, caminho: str, agente: str | None, ferramenta="Edit"):
    ev = {"hook_event_name": "PreToolUse", "tool_name": ferramenta,
          "tool_input": {"file_path": str(projeto / caminho)}}
    if agente:
        ev["agent_type"] = agente
    return ev


def iniciar_execucao(projeto: Path) -> Path:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(projeto)}
    saida = subprocess.run([sys.executable, str(HOOKS / "pipeline_estado.py"), "iniciar"],
                           capture_output=True, text=True, env=env, check=True).stdout
    return projeto / json.loads(saida)["run_dir"]


@pytest.fixture
def projeto(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("x = 1\n")
    return tmp_path


# ------------------------------------------------------------ guarda_edicao

@pytest.mark.parametrize("agente", ["analista", "planejador", "critico", "Crítico"])
def test_nao_engenheiro_nao_edita_codigo(projeto, agente):
    r = rodar_hook("guarda_edicao.py", evento_edicao(projeto, "src/app.py", agente), projeto)
    assert r.returncode == 2
    assert "Somente o agente Engenheiro" in r.stderr


def test_nao_engenheiro_escreve_em_pipeline(projeto):
    ev = evento_edicao(projeto, ".pipeline/execucoes/x/relatorio_analise.md", "analista", "Write")
    assert rodar_hook("guarda_edicao.py", ev, projeto).returncode == 0


def test_engenheiro_edita_e_edicao_e_registrada(projeto):
    run_dir = iniciar_execucao(projeto)
    r = rodar_hook("guarda_edicao.py", evento_edicao(projeto, "src/app.py", "engenheiro"), projeto)
    assert r.returncode == 0
    assert "src/app.py" in (run_dir / "edicoes.log").read_text()


def test_nenhum_subagente_altera_config_do_pipeline(projeto):
    ev = evento_edicao(projeto, ".claude/settings.json", "engenheiro")
    assert rodar_hook("guarda_edicao.py", ev, projeto).returncode == 2


def test_sessao_principal_livre_fora_do_pipeline_e_bloqueada_dentro(projeto):
    ev = evento_edicao(projeto, "src/app.py", None)
    assert rodar_hook("guarda_edicao.py", ev, projeto).returncode == 0
    iniciar_execucao(projeto)
    assert rodar_hook("guarda_edicao.py", ev, projeto).returncode == 2


@pytest.mark.parametrize("comando,bloqueia", [
    ("grep -rn foo src", False),
    ("python -m pytest -q 2>&1", False),
    ("cat src/app.py > /dev/null", False),
    ("echo x > src/app.py", True),
    ("sed -i 's/1/2/' src/app.py", True),
    ("git checkout -- src/app.py", True),
    ("Set-Content src/app.py 'x'", True),
])
def test_shell_de_nao_engenheiro(projeto, comando, bloqueia):
    ev = {"tool_name": "Bash", "tool_input": {"command": comando}, "agent_type": "critico"}
    assert (rodar_hook("guarda_edicao.py", ev, projeto).returncode == 2) is bloqueia


# ------------------------------------------------------------ portao_testes

def evento_stop(agente="engenheiro"):
    return {"hook_event_name": "SubagentStop", "agent_type": agente, "stop_hook_active": False}


def test_portao_ignora_outros_agentes(projeto):
    assert rodar_hook("portao_testes.py", evento_stop("analista"), projeto).returncode == 0


def test_portao_libera_quando_testes_passam(projeto):
    run_dir = iniciar_execucao(projeto)
    (projeto / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    assert rodar_hook("portao_testes.py", evento_stop(), projeto).returncode == 0
    assert json.loads((run_dir / "status_testes.json").read_text())["resultado"] == "passou"


def test_portao_bloqueia_quando_testes_falham_e_desiste_no_limite(projeto):
    run_dir = iniciar_execucao(projeto)
    (projeto / ".claude").mkdir()
    (projeto / ".claude" / "pipeline.json").write_text('{"max_tentativas_testes": 2}')
    (projeto / "test_falha.py").write_text("def test_falha():\n    assert False\n")

    r = rodar_hook("portao_testes.py", evento_stop(), projeto)
    assert r.returncode == 2 and "Entrega bloqueada" in r.stderr

    r = rodar_hook("portao_testes.py", evento_stop(), projeto)
    assert r.returncode == 0  # limite atingido: libera o agente...
    status = json.loads((run_dir / "status_testes.json").read_text())
    assert status["resultado"] == "falhou" and status["esgotado"]  # ...mas a entrega fica bloqueada


def test_portao_sem_testes_bloqueia(projeto):
    iniciar_execucao(projeto)
    r = rodar_hook("portao_testes.py", evento_stop(), projeto)
    assert r.returncode == 2 and "Nenhuma suíte" in r.stderr


def test_portao_modo_prompt_sem_edicao_nao_roda_testes(projeto):
    run_dir = iniciar_execucao(projeto)
    (run_dir / "modo_engenheiro.txt").write_text("prompt")
    (projeto / "test_falha.py").write_text("def test_falha():\n    assert False\n")
    assert rodar_hook("portao_testes.py", evento_stop(), projeto).returncode == 0
    assert json.loads((run_dir / "status_testes.json").read_text())["resultado"] == "nao_aplicavel"
