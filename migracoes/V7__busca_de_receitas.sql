-- Busca de receitas na web aberta para uma pessoa depois de um 👎 (RN26, spec 186).
-- Guarda só o identificador anônimo e os nomes dos alimentos (RN30); a pergunta não fica
-- aqui. As receitas encontradas ficam com a fonte (RN10) e a licença "a conferir". A tela
-- mostra só as buscas dos últimos 3 dias.

CREATE TABLE busca_de_receitas (
    id                    UUID         PRIMARY KEY,
    identificador_anonimo UUID         NOT NULL,
    alimentos             JSONB        NOT NULL,
    situacao              VARCHAR(20)  NOT NULL DEFAULT 'buscando'
        CHECK (situacao IN ('buscando', 'concluida', 'sem_resultado')),
    receitas              JSONB        NOT NULL DEFAULT '[]'::jsonb,
    vista                 BOOLEAN      NOT NULL DEFAULT false,
    criada_em             TIMESTAMPTZ  NOT NULL DEFAULT now(),
    concluida_em          TIMESTAMPTZ
);

CREATE INDEX idx_busca_de_receitas_pessoa
    ON busca_de_receitas (identificador_anonimo, criada_em DESC);
