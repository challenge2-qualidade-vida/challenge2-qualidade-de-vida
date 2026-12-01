"""Intenção do pedido e o agente que a atende (spec do chat da Mia).

Nesta versão, a intenção sai de regras determinísticas sobre o texto. A identificação pelo
LLM (fluxos-e-contratos.md, seção 2) depende de um prompt novo no Langfuse e fica para depois.
"""

import re
import unicodedata
from enum import StrEnum


class Intencao(StrEnum):
    LER_RECIBO = "ler_recibo"
    VERIFICAR_ALEGACAO = "verificar_alegacao"
    VER_GASTOS = "ver_gastos"
    RECEITAS_E_ALIMENTACAO = "receitas_e_alimentacao"


class Agente(StrEnum):
    MIA = "mia"
    MIAURICIO = "miauricio"
    RECIBALDO = "recibaldo"
    CIFRAO = "cifrao"


AGENTE_DA_INTENCAO = {
    Intencao.LER_RECIBO: Agente.RECIBALDO,
    Intencao.VERIFICAR_ALEGACAO: Agente.MIA,
    Intencao.VER_GASTOS: Agente.CIFRAO,
    Intencao.RECEITAS_E_ALIMENTACAO: Agente.MIAURICIO,
}

# pedidos para conferir uma afirmação sobre alimentação
_ALEGACAO = re.compile(
    r"\b(E VERDADE|SERA QUE|VERDADE QUE|MITO|FAKE|VERIFI\w*|CONFIR\w*|CONFER\w*|"
    r"FAZ MAL|FAZ BEM|CURA\w*|EMAGREC\w*|ENGORD\w*|AUMENTA\w* O COLESTEROL)\b"
)
# gastos, orçamento e contas: assunto do Cifrão
_GASTOS = re.compile(
    r"\b(GASTEI|GASTO\w*|GASTAMOS|DESPESA\w*|ORCAMENTO\w*|RENDA|SALARIO|BOLETO\w*|"
    r"CONTAS? A PAGAR|QUANTO PAGUEI|FATURA\w*|DIAGNOSTICO FINANCEIRO)\b"
)
# receita "com o que comprei": usa os alimentos do último recibo da conversa
_COM_O_RECIBO = re.compile(
    r"\b(COM ISSO|COM ESSES?|COM ESTES?|COM O QUE (EU )?COMPREI|COM AS? COMPRAS?|"
    r"COM A NOTA|DA NOTA|DO RECIBO|COM O RECIBO|QUE COMPREI)\b"
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sem_acento.upper()).strip()


def identificar_intencao(texto: str, tem_anexo: bool) -> Intencao:
    """Anexo vai ao Recibaldo; depois, alegação, gastos e, no resto, o Miau-ricio."""
    if tem_anexo:
        return Intencao.LER_RECIBO
    normalizado = _normalizar(texto)
    if _ALEGACAO.search(normalizado):
        return Intencao.VERIFICAR_ALEGACAO
    if _GASTOS.search(normalizado):
        return Intencao.VER_GASTOS
    return Intencao.RECEITAS_E_ALIMENTACAO


def usa_o_ultimo_recibo(texto: str) -> bool:
    """O pedido se refere ao que a pessoa comprou ("com isso", "com o que comprei")."""
    return bool(_COM_O_RECIBO.search(_normalizar(texto)))


# o pedido em volta da afirmação ("É verdade que…?", "Verifique:"), que tira a busca de
# evidências do limiar: com a moldura, "ovo aumenta o colesterol" caiu de 0,852 para 0,841
_MOLDURA_NO_INICIO = re.compile(
    r"^\s*(?:(?:mia|ei|oi)\s*[,!:]?\s*)?"
    r"(?:(?:é|e)\s+verdade\s+(?:que\s+)?|ser[áa]\s+que\s+|(?:isso\s+)?(?:é|e)\s+mito\s+(?:que\s+)?|"
    r"verifi(?:que|ca|car)\s*(?:se\s+|que\s+|:\s*)?|confir(?:me|ma|mar)\s*(?:se\s+|que\s+|:\s*)?|"
    r"confer(?:e|ir)\s*(?:se\s+|que\s+|:\s*)?|(?:me\s+)?diga\s+se\s+|(?:é|e)\s+certo\s+que\s+)",
    re.IGNORECASE,
)
_MOLDURA_NO_FIM = re.compile(
    r"[\s,]*(?:(?:é|e)\s+verdade|(?:é|e)\s+mito|n[ãa]o\s+(?:é|e)|procede)?\s*[?!.]*\s*$",
    re.IGNORECASE,
)


def alegacao_do_pedido(texto: str) -> str:
    """A afirmação a verificar, sem o pedido em volta.

    "É verdade que ovo aumenta o colesterol?" → "Ovo aumenta o colesterol".
    Sem moldura, o texto fica como está (só sem a pontuação final).
    """
    alegacao = _MOLDURA_NO_FIM.sub("", _MOLDURA_NO_INICIO.sub("", texto.strip()))
    alegacao = alegacao.strip(" ,:;")
    if not alegacao:
        return texto.strip()
    return alegacao[0].upper() + alegacao[1:]
