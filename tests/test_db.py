import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from db import ErroValidacao, LIMITE_MAXIMO, montar_consulta, serializar, validar_registro  # noqa: E402


def test_consulta_sem_filtros_ordena_desc_com_limite_padrao():
    sql, params = montar_consulta()
    assert sql == ("SELECT id, problema, causa, risco, solucao, data FROM registros "
                   "ORDER BY data DESC, id DESC LIMIT %s")
    assert params == [20]


def test_termo_busca_em_todas_colunas_de_texto():
    sql, params = montar_consulta(termo="login")
    assert "(problema ILIKE %s OR causa ILIKE %s OR risco ILIKE %s OR solucao ILIKE %s)" in sql
    assert params[:4] == ["%login%"] * 4


def test_filtros_combinados_com_and():
    sql, params = montar_consulta(id=3, risco="alta", data_inicio="2026-12-01",
                                  data_fim="2026-12-31", limite=5, ordem="asc")
    assert "id = %s AND risco ILIKE %s AND data >= %s::timestamptz AND " \
           "data < (%s::date + INTERVAL '1 day')" in sql
    assert sql.endswith("ORDER BY data ASC, id ASC LIMIT %s")
    assert params == [3, "%alta%", "2026-12-01", "2026-12-31", 5]


def test_curingas_do_like_sao_escapados():
    _, params = montar_consulta(problema="100%_ok")
    assert params[0] == "%100\\%\\_ok%"


def test_limite_maximo_e_validacoes():
    assert montar_consulta(limite=10_000)[1][-1] == LIMITE_MAXIMO
    with pytest.raises(ErroValidacao):
        montar_consulta(limite=0)
    with pytest.raises(ErroValidacao):
        montar_consulta(ordem="id; DROP TABLE registros")
    with pytest.raises(ErroValidacao):
        montar_consulta(data_inicio="20/12/2026")


def test_validar_registro():
    assert validar_registro(" p ", "c", "r", "s") == ("p", "c", "r", "s", None)
    assert validar_registro("p", "c", "r", "s", "2026-12-20T10:00:00-03:00")[-1] == "2026-12-20T10:00:00-03:00"
    with pytest.raises(ErroValidacao):
        validar_registro("p", "  ", "r", "s")


def test_serializar_datas():
    d = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
    assert serializar({"id": 1, "data": d}) == {"id": 1, "data": "2026-12-20T10:00:00+00:00"}
