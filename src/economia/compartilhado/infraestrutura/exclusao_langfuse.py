"""Os registros da pessoa no Langfuse, para a exclusão (H1, spec 180).

As perguntas ao Miau-ricio levam o identificador anônimo como `user_id` (observabilidade da
API): os traces da pessoa são achados pelas observações com esse `user_id` e apagados com
`trace.delete_multiple`, que apaga junto as observações e os scores (o juiz e a avaliação da
pessoa). A exclusão no Langfuse é assíncrona: o trace some em alguns minutos.
"""

from typing import Any

from economia.compartilhado.infraestrutura.notas_langfuse import _paginas

TAMANHO_DO_LOTE = 100


class TracesDaPessoaLangfuse:
    nome = "traces no Langfuse"

    def __init__(self, cliente: Any) -> None:
        self._cliente = cliente

    def _traces(self, identificador: str) -> list[str]:
        traces: dict[str, None] = {}
        for observacao in _paginas(
            self._cliente.api.observations.get_many,
            user_id=identificador,
            fields="core",
        ):
            if observacao.trace_id:
                traces[observacao.trace_id] = None
        return list(traces)

    def contar(self, identificador: str) -> int:
        return len(self._traces(identificador))

    def apagar(self, identificador: str) -> int:
        traces = self._traces(identificador)
        for inicio in range(0, len(traces), TAMANHO_DO_LOTE):
            self._cliente.api.trace.delete_multiple(
                trace_ids=traces[inicio : inicio + TAMANHO_DO_LOTE]
            )
        return len(traces)
