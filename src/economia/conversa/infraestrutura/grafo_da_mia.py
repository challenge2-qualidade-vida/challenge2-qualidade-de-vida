"""Orquestrador da Mia com o LangGraph (spec do chat da Mia).

Um nó por agente e um nó de conferência. A aresta condicional da entrada usa a intenção já
calculada pelo código: o LangGraph só executa, quem decide o caminho é a regra da intenção.
O estado do grafo guarda o `EstadoDaMia` inteiro numa chave só, como no grafo da verificação.
"""

from collections.abc import Callable, Mapping
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from economia.conversa.aplicacao.conversar_com_mia import EstadoDaMia, NoDaMia
from economia.conversa.dominio.intencao import Intencao

NO_DA_CONFERENCIA = "conferir"


class EstadoDoGrafo(TypedDict):
    estado: EstadoDaMia


def _no_do_grafo(no: NoDaMia) -> Callable[[EstadoDoGrafo], EstadoDoGrafo]:
    def executar(estado: EstadoDoGrafo) -> EstadoDoGrafo:
        return {"estado": no(estado["estado"])}

    return executar


class GrafoDaMia:
    def compilar(self, nos: Mapping[Intencao, NoDaMia], conferir: NoDaMia):
        grafo = StateGraph(EstadoDoGrafo)
        for intencao, executar in nos.items():
            grafo.add_node(str(intencao), _no_do_grafo(executar))
            grafo.add_edge(str(intencao), NO_DA_CONFERENCIA)
        grafo.add_node(NO_DA_CONFERENCIA, _no_do_grafo(conferir))
        grafo.add_conditional_edges(
            START,
            lambda estado: str(estado["estado"].intencao),
            {str(intencao): str(intencao) for intencao in nos},
        )
        grafo.add_edge(NO_DA_CONFERENCIA, END)
        return grafo.compile()

    def rodar(
        self,
        estado: EstadoDaMia,
        nos: Mapping[Intencao, NoDaMia],
        conferir: NoDaMia,
    ) -> EstadoDaMia:
        return self.compilar(nos, conferir).invoke({"estado": estado})["estado"]
