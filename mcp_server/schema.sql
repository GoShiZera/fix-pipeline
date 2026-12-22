-- As tabelas são criadas automaticamente pelo servidor MCP; mantido aqui para referência.

-- Banco local (padrão): SQLite em pipeline_registros/registros.db
CREATE TABLE IF NOT EXISTS registros (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    problema  TEXT NOT NULL,
    causa     TEXT NOT NULL,
    risco     TEXT NOT NULL,
    solucao   TEXT NOT NULL,
    data      TEXT NOT NULL            -- horário local, 'AAAA-MM-DD HH:MM:SS'
);
CREATE INDEX IF NOT EXISTS registros_data_idx ON registros (data);

-- PostgreSQL (REGISTROS_BANCO=postgres):
-- CREATE TABLE IF NOT EXISTS registros (
--     id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
--     problema  TEXT        NOT NULL,
--     causa     TEXT        NOT NULL,
--     risco     TEXT        NOT NULL,
--     solucao   TEXT        NOT NULL,
--     data      TIMESTAMPTZ NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS registros_data_idx ON registros (data);
