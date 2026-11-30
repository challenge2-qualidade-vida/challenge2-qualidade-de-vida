"""Anonimização do texto lido por OCR antes de gravar qualquer arquivo (RN30).

Parte do `economia.compartilhado.mascaramento` (e-mail, CPF, telefone, cartão, chave de
NFC-e) e acrescenta o que aparece em comprovantes e cupons e o mascaramento genérico não
pega: nomes depois de rótulos (Nome, Titular, Favorecido, Pagador...), nome impresso ao
lado do CPF, CPF parcialmente oculto, agência e conta, e a saudação do programa de
fidelidade ("OLA MONICA").

Estas regras são o ponto de partida do mascaramento do pipeline de OCR (#93) e devem ir
para `compartilhado/mascaramento.py`, com testes, na implementação.
"""

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from economia.compartilhado.mascaramento import mascarar_texto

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


def anonimizar(texto: str) -> str:
    """Devolve o texto sem dados pessoais. Aplique antes de gravar ou registrar."""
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
