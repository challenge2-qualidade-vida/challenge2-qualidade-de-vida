-- Histórico de conversas da pessoa logada, por 3 dias (RN41, proposta de 10/12/2026). As
-- mensagens vencidas são apagadas pela própria API ao gravar e ao listar.

CREATE TABLE historico_de_conversas (
    id         UUID         NOT NULL PRIMARY KEY,
    conta_id   UUID         NOT NULL REFERENCES conta (id) ON DELETE CASCADE,
    agente     VARCHAR(20)  NOT NULL,
    pergunta   TEXT         NOT NULL,
    resposta   TEXT         NOT NULL,
    dados      JSONB        NOT NULL DEFAULT '{}'::jsonb,
    criada_em  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX idx_historico_conta_criada_em ON historico_de_conversas (conta_id, criada_em DESC);
CREATE INDEX idx_historico_criada_em ON historico_de_conversas (criada_em);
