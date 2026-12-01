"""Caso de uso: responder perguntas de calorias e nutrientes pela TACO (#22).

Fluxo: alimento da pergunta → linha da TACO → texto montado pelo código, com a fonte (RN10).
O LLM não participa: os números vêm da tabela (RN01, RN12). Sem o alimento na TACO, a
resposta diz que não encontrou (RN11), em vez de deixar a pergunta seguir para o RAG.
"""

from economia.receitas.aplicacao.portas import CatalogoNutricional
from economia.receitas.dominio.modelos import (
    RespostaComFontes,
    TipoDeTrecho,
    Trecho,
    TrechoRecuperado,
)
from economia.receitas.dominio.nutricao import (
    FONTE_TACO,
    InformacaoNutricional,
    Nutriente,
    alternativas,
    encontrar_alimentos,
    montar_texto,
    nutrientes_da_resposta,
)

DOCUMENTO_TACO = "taco-2011"
NAO_ENCONTREI_NA_TACO = (
    "Não encontrei esse alimento na Tabela Brasileira de Composição de Alimentos (TACO). "
    'Tente escrever o nome do alimento e o preparo, por exemplo "arroz integral cozido". '
    "Prefiro não responder a inventar um valor."
)


def trecho_da_tabela(
    informacao: InformacaoNutricional, nutrientes: tuple[Nutriente, ...]
) -> Trecho:
    """A linha da TACO como trecho citado, para a resposta mostrar a fonte como as outras."""
    conteudo = "; ".join(
        f"{n.nome}: {informacao.valor(n).formatar(n.unidade)}" for n in nutrientes
    )
    return Trecho(
        id=f"{DOCUMENTO_TACO}-{informacao.numero}",
        tipo=TipoDeTrecho.CONHECIMENTO,
        documento_id=DOCUMENTO_TACO,
        titulo=f"TACO, alimento {informacao.numero}: {informacao.descricao}",
        texto=informacao.descricao,
        conteudo=f"{informacao.descricao} (por 100 g). {conteudo}.",
        fonte=FONTE_TACO,
        secao=f"Tabela 1, {informacao.grupo}",
        pagina=informacao.pagina,
    )


class ConsultarInformacaoNutricional:
    def __init__(self, catalogo: CatalogoNutricional):
        self._catalogo = catalogo

    def responder(self, pergunta: str) -> RespostaComFontes:
        encontrados = encontrar_alimentos(pergunta, self._catalogo.alimentos())
        if not encontrados:
            return RespostaComFontes(texto=NAO_ENCONTREI_NA_TACO, encontrou=False)
        informacao = encontrados[0]
        nutrientes = nutrientes_da_resposta(pergunta)
        usado = TrechoRecuperado(trecho_da_tabela(informacao, nutrientes), score=1.0)
        return RespostaComFontes(
            texto=montar_texto(
                informacao, nutrientes, alternativas(pergunta, encontrados)
            ),
            encontrou=True,
            trechos=(usado,),
            fontes=(FONTE_TACO,),
        )
