-- Aceite do termo de consentimento (H6, RN25 revista em 10/12/2026). Uma linha por pessoa e
-- versão do termo; a revogação marca `revogado_em`. A pessoa é só o identificador anônimo.

CREATE TABLE consentimento (
    identificador_anonimo UUID         NOT NULL,
    versao_do_termo       VARCHAR(20)  NOT NULL,
    aceito_em             TIMESTAMPTZ  NOT NULL,
    revogado_em           TIMESTAMPTZ,
    PRIMARY KEY (identificador_anonimo, versao_do_termo)
);
