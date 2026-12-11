"""Logs em JSON, uma linha por evento, para a API e o worker (G10, grafana-loki.md seção 4).

Cada linha tem os campos fixos (`momento`, `nivel`, `evento`, `mensagem`, `modulo`,
`ambiente`, `versao`) e os campos de correlação da requisição (`id_da_requisicao`). Os campos
de um evento vêm pelo `extra` do logging:

    logger.info("Pergunta respondida", extra={"evento": "pergunta_respondida", "duracao_ms": 120})

RN30: campos com texto da pessoa (pergunta, comentário, itens) nunca entram no log. Se alguém
passar um deles por engano, o valor sai trocado por um marcador.
"""

import hashlib
import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

id_da_requisicao: ContextVar[str | None] = ContextVar("id_da_requisicao", default=None)

# atributos que todo LogRecord já tem; o resto veio pelo `extra`
_DO_LOGGING = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}
# campos com texto da pessoa (RN30): nunca vão ao log
CAMPOS_PROIBIDOS = frozenset(
    {"pergunta", "comentario", "texto", "alegacao", "mensagem_da_pessoa", "itens"}
)
OMITIDO = "[omitido]"


def resumo_da_pessoa(identificador: str | None) -> str | None:
    """Hash curto do identificador anônimo: conta pessoas distintas sem guardar o id."""
    if not identificador:
        return None
    return hashlib.sha256(identificador.encode()).hexdigest()[:12]


class FormatadorJson(logging.Formatter):
    def __init__(self, ambiente: str, versao: str):
        super().__init__()
        self._ambiente = ambiente
        self._versao = versao

    def format(self, registro: logging.LogRecord) -> str:
        linha = {
            "momento": datetime.fromtimestamp(registro.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "nivel": registro.levelname,
            "evento": getattr(registro, "evento", None) or "log",
            "mensagem": registro.getMessage(),
            "modulo": registro.name,
            "ambiente": self._ambiente,
            "versao": self._versao,
        }
        if requisicao := id_da_requisicao.get():
            linha["id_da_requisicao"] = requisicao
        for chave, valor in vars(registro).items():
            if chave in _DO_LOGGING or chave == "evento" or chave in linha:
                continue
            linha[chave] = OMITIDO if chave in CAMPOS_PROIBIDOS else valor
        if registro.exc_info:
            linha["excecao"] = self.formatException(registro.exc_info)
        return json.dumps(linha, ensure_ascii=False, default=str)


def configurar_logs(ambiente: str, versao: str, nivel: str = "INFO") -> None:
    """Troca os handlers da raiz por um só, em JSON no stdout. Idempotente.

    Os loggers do uvicorn passam a sair pela raiz; o log de acesso do uvicorn é desligado,
    porque a API registra cada requisição no `requisicao_concluida`.
    """
    raiz = logging.getLogger()
    for handler in list(raiz.handlers):
        raiz.removeHandler(handler)
    saida = logging.StreamHandler(sys.stdout)
    saida.setFormatter(FormatadorJson(ambiente, versao))
    raiz.addHandler(saida)
    raiz.setLevel(nivel)
    for nome in ("uvicorn", "uvicorn.error"):
        logging.getLogger(nome).handlers.clear()
        logging.getLogger(nome).propagate = True
    logging.getLogger("uvicorn.access").disabled = True
