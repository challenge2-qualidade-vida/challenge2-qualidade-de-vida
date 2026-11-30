-- Gasto do mês por pessoa e por categoria do estabelecimento (RN33, POC seção 8.6).
-- A pessoa é identificada só pelo identificador anônimo (RN30); o valor é em centavos (RN01).
CREATE TABLE gasto_do_mes (
    identificador_anonimo UUID        NOT NULL,
    ano_mes               CHAR(7)     NOT NULL CHECK (ano_mes ~ '^\d{4}-\d{2}$'),
    categoria             VARCHAR(20) NOT NULL CHECK (categoria IN ('mercado', 'farmacia', 'outro')),
    valor_centavos        BIGINT      NOT NULL CHECK (valor_centavos >= 0),
    quantidade_notas      INTEGER     NOT NULL CHECK (quantidade_notas > 0),
    atualizado_em         TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (identificador_anonimo, ano_mes, categoria)
);
