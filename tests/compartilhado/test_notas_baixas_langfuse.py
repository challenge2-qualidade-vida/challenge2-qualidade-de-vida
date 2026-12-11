"""Leitura das respostas com nota baixa do juiz no Langfuse, para a curadoria (G4)."""

from types import SimpleNamespace as Obj

from economia.compartilhado.infraestrutura.notas_langfuse import (
    respostas_com_nota_baixa,
)


class ClienteFalso:
    def __init__(self, notas, observacoes):
        self.filtros = []
        cliente = self

        class Scores:
            def get_many(self, **filtros):
                cliente.filtros.append(filtros)
                return Obj(data=notas, meta=Obj(cursor=None))

        class Observacoes:
            def get_many(self, trace_id, **filtros):
                return Obj(data=observacoes.get(trace_id, []), meta=Obj(cursor=None))

        self.api = Obj(scores=Scores(), observations=Observacoes())


def _nota(trace, valor, ambiente="producao"):
    return Obj(
        name="fidelidade",
        value=valor,
        environment=ambiente,
        subject={"trace_id": trace},
    )


def _raiz(pergunta):
    return Obj(input={"pergunta": pergunta})


def test_fica_com_a_menor_nota_abaixo_do_limiar_no_ambiente_da_producao():
    cliente = ClienteFalso(
        [
            _nota("a", 0.6),
            _nota("a", 0.4),
            _nota("b", 0.9),
            _nota("c", 0.1, ambiente="local"),
            _nota("d", None),
            _nota("e", 0.5),
        ],
        {"a": [_raiz("Como guardar alface?")], "e": []},
    )

    respostas = respostas_com_nota_baixa(
        cliente, "fidelidade", "2026-12-01", 0.7, "miau-ricio.pergunta", "pergunta"
    )

    # "e" não tem a pergunta na observação raiz e fica de fora
    assert respostas == [
        {"trace_id": "a", "nota": 0.4, "pergunta": "Como guardar alface?"}
    ]
    assert cliente.filtros[0]["name"] == "fidelidade"
    assert cliente.filtros[0]["from_timestamp"] == "2026-12-01"


def test_sem_ambiente_aceita_todas_as_notas():
    cliente = ClienteFalso(
        [_nota("c", 0.1, ambiente="local")], {"c": [_raiz("Arroz?")]}
    )
    assert respostas_com_nota_baixa(
        cliente, "fidelidade", None, 0.7, "x", "pergunta", ambiente=None
    ) == [{"trace_id": "c", "nota": 0.1, "pergunta": "Arroz?"}]
