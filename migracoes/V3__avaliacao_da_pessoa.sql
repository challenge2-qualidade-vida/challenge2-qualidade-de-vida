-- Avaliação da pessoa sobre as respostas (G3, spec 180-feedback-e-llmops).
-- Uma avaliação por pessoa e resposta: a nova substitui a anterior. A pergunta e o
-- comentário chegam aqui já mascarados (RN30). A pessoa é só o identificador anônimo.

CREATE TABLE avaliacao_da_pessoa (
    id_da_resposta        VARCHAR(64)  NOT NULL,
    identificador_anonimo UUID         NOT NULL,
    agente                VARCHAR(20)  NOT NULL CHECK (agente IN ('miau-ricio', 'verificacao', 'mia')),
    pergunta              TEXT         NOT NULL,
    util                  BOOLEAN      NOT NULL,
    motivo                VARCHAR(30)  CHECK (
        motivo IN ('nao_encontrou_receita', 'resposta_errada', 'nao_respondeu', 'outro')
    ),
    comentario            VARCHAR(500),
    criada_em             TIMESTAMPTZ  NOT NULL DEFAULT now(),
    atualizada_em         TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (id_da_resposta, identificador_anonimo),
    CHECK (NOT util OR motivo IS NULL)
);

CREATE INDEX idx_avaliacao_da_pessoa_atualizada_em
    ON avaliacao_da_pessoa (atualizada_em);
