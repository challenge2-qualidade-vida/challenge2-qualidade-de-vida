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
