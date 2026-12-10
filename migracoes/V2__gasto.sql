
-- Um registro financeiro por documento revisado (RN01, RN02, RN30, RN33).
-- A V1 é preservada como histórico; os acumulados antigos não são migrados.

CREATE TABLE gasto (
    documento_id          VARCHAR(255) NOT NULL PRIMARY KEY,
    identificador_anonimo UUID         NOT NULL,
    ano_mes               CHAR(7)      NOT NULL CHECK (ano_mes ~ '^\d{4}-(0[1-9]|1[0-2])$'),
    categoria             VARCHAR(20)  NOT NULL CHECK (categoria IN ('mercado', 'farmacia', 'outro')),
    valor_centavos        BIGINT       NOT NULL CHECK (valor_centavos >= 0),
    mes_presumido         BOOLEAN      NOT NULL DEFAULT FALSE,
    registrado_em         TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX idx_gasto_pessoa_mes
    ON gasto (identificador_anonimo, ano_mes);
