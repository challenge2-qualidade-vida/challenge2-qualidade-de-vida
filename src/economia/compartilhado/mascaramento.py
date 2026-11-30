"""Mascaramento de dados pessoais antes do registro no Langfuse (RN30).

Funções puras, sem dependência do Langfuse: a infraestrutura passa `mascarar` ao cliente
(`Langfuse(mask=...)`), e o SDK a aplica a toda entrada, saída e metadado antes do envio.

O mascaramento é por padrões. Pega e-mail, CPF, telefone, cartão e chave de NFC-e; não pega
nomes próprios nem restrições de saúde escritas por extenso (ver os riscos na spec 29).
"""

import logging
import re
from collections.abc import Mapping
from typing import Any

logger = logging.getLogger(__name__)

FALHA = "[MASCARAMENTO_FALHOU]"

# a ordem importa: a chave de NFC-e (44 dígitos) e o cartão vêm antes do CPF e do telefone,
# para um número longo não ser cortado em pedaços por um padrão mais curto
_PADROES: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[EMAIL]"),
    (re.compile(r"(?<!\d)(?:\d{4}\s?){11}(?!\d)"), "[CHAVE_NFCE]"),
    (re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"), "[CARTAO]"),
    (re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)"), "[CPF]"),
    (
        re.compile(r"(?<!\d)(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?9?\d{4}[-\s]?\d{4}(?!\d)"),
        "[TELEFONE]",
    ),
)


def mascarar_texto(texto: str) -> str:
    """Troca os dados pessoais do texto pelos marcadores."""
    for padrao, marcador in _PADROES:
        texto = padrao.sub(marcador, texto)
    return texto


def mascarar_dado(dado: Any) -> Any:
    """Mascara textos dentro de dicionários, listas e tuplas. O resto passa igual."""
    if isinstance(dado, str):
        return mascarar_texto(dado)
    if isinstance(dado, Mapping):
        return {chave: mascarar_dado(valor) for chave, valor in dado.items()}
    if isinstance(dado, list | tuple):
        return [mascarar_dado(valor) for valor in dado]
    return dado


def mascarar(*, data: Any, **_: Any) -> Any:
    """Função de mascaramento no formato do SDK do Langfuse.

    Se o mascaramento falhar, nada do conteúdo original é enviado: o registro leva só o
    marcador de falha.
    """
    try:
        return mascarar_dado(data)
    except Exception:
        logger.warning(
            "Falha no mascaramento: o registro vai sem o conteúdo", exc_info=True
        )
        return FALHA


# --- documentos (notas fiscais e comprovantes lidos por OCR) ---

NOME = "[NOME]"

_ROTULOS_NOME = (
    r"nome|titular|favorecido|pagador|cliente|remetente|destinat[aá]rio|origem|"
    r"benefici[aá]rio|cajero|atendid[oa] por|vendedor\(a\)|endere[cç]o"
)
# Agência ou conta sozinha na linha: o número vem na de baixo (prints de banco digital).
# No texto inteiro o _AGENCIA_CONTA já pega esse caso, porque \s atravessa a quebra de
# linha; a regra separada serve para quem trata uma linha de cada vez (tarjas nas fotos).
ROTULO_CONTA_SOZINHO = re.compile(r"(?i)^\s*(ag[eê]ncia|conta)\s*:?\s*$")
# Rótulo seguido do conteúdo na mesma linha
_ROTULO_MESMA_LINHA = re.compile(rf"(?im)^(\s*(?:{_ROTULOS_NOME})\s*:?\s+)(\S.*)$")
# Rótulo sozinho na linha: o nome vem na linha de baixo (comprovantes de banco digital)
_ROTULO_SOZINHO = re.compile(rf"(?im)^(\s*(?:{_ROTULOS_NOME})\s*:?\s*)$")
_CPF_PARCIAL = re.compile(
    r"(?<!\d)\*{0,3}\.?\d{0,3}[.*]+\*{3}[.*]+\*{0,3}-?\d{2}(?!\d)|\*{3}\.?\d{3}\.?\d{3}-?\*{2}"
)
_NOME_APOS_CPF = re.compile(r"(\[CPF\][ \t\-:]*)([A-ZÀ-Ú]{2,}(?:[ \t]+[A-ZÀ-Ú]{2,})*)")
# Linha só com letras maiúsculas logo depois de uma linha com CPF: é o nome do consumidor
_SO_NOME = re.compile(r"^\s*[A-ZÀ-Ú]{2,}(?:\s+[A-ZÀ-Ú]{2,})+\s*$")
_AGENCIA_CONTA = re.compile(
    r"(?i)\b(ag[eê]ncia|ag\.|conta(?:\s+creditada)?|cc|c/c)(\s*:?\s*)([\d][\d.\-/ ]{2,}[\dXx])"
)
_SAUDACAO = re.compile(r"(?i)\bOL[AÁ]\s?([A-ZÀ-Ú]{2,})")
# Código de boleto ou de barras: o de concessionária traz o número de cliente da pessoa
ROTULO_BOLETO = re.compile(
    r"(?i)c[oóô]d(?:igo|\.)?\s*d[oe]\s*(?:boleto|barras)|linha\s+digit[aá]vel"
)
_BOLETO = re.compile(
    r"(?i)(c[oóô]d(?:igo|\.)?\s*d[oe]\s*(?:boleto|barras)|linha\s+digit[aá]vel)"
    r"(\s*:?\s*)([\d][\d\s.\-]{18,}\d)"
)


def mascarar_documento(texto: str) -> str:
    """Mascara o texto lido de uma nota ou comprovante (RN15, RN30).

    Além do `mascarar_texto`, pega o que aparece em documentos e o mascaramento por padrões
    não pega: nome depois de rótulo (Nome, Titular, Favorecido, Pagador...) ou ao lado do
    CPF, CPF parcialmente oculto, agência e conta, código de boleto e a saudação de
    programa de fidelidade. Regras calibradas no benchmark de OCR (29/11/2026).
    """
    # conta e agência antes do mascaramento genérico, que cortaria o número no padrão de CPF
    texto = _AGENCIA_CONTA.sub(lambda m: m.group(1) + m.group(2) + "[CONTA]", texto)
    texto = _BOLETO.sub(lambda m: m.group(1) + m.group(2) + "[BOLETO]", texto)
    texto = mascarar_texto(texto)
    texto = _CPF_PARCIAL.sub("[CPF]", texto)
    texto = _NOME_APOS_CPF.sub(lambda m: m.group(1) + NOME, texto)
    texto = _SAUDACAO.sub("OLA " + NOME, texto)
    texto = _ROTULO_MESMA_LINHA.sub(lambda m: m.group(1) + NOME, texto)

    linhas = texto.split("\n")
    for i, linha in enumerate(linhas[:-1]):
        if (
            _ROTULO_SOZINHO.match(linha)
            and linhas[i + 1].strip()
            or "[CPF]" in linha
            and _SO_NOME.match(linhas[i + 1])
        ):
            linhas[i + 1] = NOME
    return "\n".join(linhas)
