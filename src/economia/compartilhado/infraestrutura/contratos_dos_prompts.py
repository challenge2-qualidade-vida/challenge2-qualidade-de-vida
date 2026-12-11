"""Contrato dos prompts: o que toda versão de cada prompt precisa ter (spec 29).

Usado pelos testes de contrato (`pytest -m langfuse`) e pelo `promover-prompt` (E2, spec 180),
que confere a versão candidata antes de avaliá-la.
"""

from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
    TODOS_OS_AVALIADORES,
)

# prompt → trechos que toda versão precisa ter, porque o código depende deles
CONTRATOS = {
    # a segunda tentativa troca {resposta} pela resposta sem citação
    "miau-ricio/pedido_de_citacao": ("{resposta}", "[1]"),
    # o código lê os dois campos do JSON (IngredientesDaPergunta)
    "miau-ricio/extrair_ingredientes": ("ingredientes_pt", "ingredientes_en"),
    # o modo puro lê os dois campos do JSON (RespostaSemBase)
    "miau-ricio/resposta_sem_base": ("encontrou", "resposta"),
    # o texto livre não tem variáveis; o código só precisa de um prompt não vazio
    "miau-ricio/resposta_com_fontes": (),
    # o Analysis lê os três campos do JSON (SaidaDaAnalise, spec 79)
    "verificacao/analise": ("classificacao", "justificativa", "citacoes"),
    # o Validation lê os dois campos do JSON (SaidaDaContradicao, spec 79)
    "verificacao/validacao": ("contradiz", "explicacao"),
    # o Communication lê o campo do JSON (SaidaDaComunicacao, spec 83)
    "verificacao/comunicacao": ("mensagem",),
    # o Recibaldo lê os campos do JSON (NotaEstruturada, spec 93)
    "recibaldo/estruturar_itens": (
        "descricao",
        "quantidade",
        "unidade",
        "preco_unitario",
        "valor_total",
        "desconto",
        "valor_a_pagar",
    ),
    **{
        f"juiz/{a.prompt}": tuple("{{" + v + "}}" for v in a.variaveis)
        for a in TODOS_OS_AVALIADORES
    },
}


def trechos_que_faltam(nome: str, texto: str) -> list[str]:
    """Os trechos do contrato que o texto não tem; prompt vazio falta tudo."""
    if not texto.strip():
        return ["(prompt vazio)"]
    return [trecho for trecho in CONTRATOS.get(nome, ()) if trecho not in texto]
