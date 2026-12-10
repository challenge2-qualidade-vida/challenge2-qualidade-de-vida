-- Conta da pessoa (spec 180-feedback-e-llmops, fase 2b). A senha fica só como hash
-- scrypt; quem entra pelo Google não tem senha. A conta guarda o identificador anônimo, que
-- liga os gastos, o consentimento e as avaliações feitas antes do login.

CREATE TABLE conta (
    id                    UUID         NOT NULL PRIMARY KEY,
    nome                  VARCHAR(100) NOT NULL,
    email                 VARCHAR(254) NOT NULL UNIQUE,
    email_verificado      BOOLEAN      NOT NULL DEFAULT FALSE,
    hash_da_senha         VARCHAR(255),
    google_sub            VARCHAR(255) UNIQUE,
    identificador_anonimo UUID         NOT NULL,
    criada_em             TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CHECK (hash_da_senha IS NOT NULL OR google_sub IS NOT NULL)
);
