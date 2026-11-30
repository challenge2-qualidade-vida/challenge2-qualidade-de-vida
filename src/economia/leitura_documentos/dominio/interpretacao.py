"""Interpretação por regras do texto de uma NFC-e: itens, total, CNPJ e data.

Cobre os layouts vistos no benchmark de OCR (spec 93): o item numa linha só
(`16233 RIFOCINA SPRAY 20ML + 1 FR 28,84 28,84`), a descrição numa linha e os valores na
seguinte (`0001 0001406 TOMATE ITALIA KG` / `0,405 KG 13,49 5,46`) e o desconto em linha
própria (`Desconto(-) -R$ 35,84`, `Desconto: 31,01 Subtotal: 161,58`). Quando as regras não
fecham a soma com o total, o Recibaldo pede a estruturação ao LLM (camada de aplicação).
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from economia.leitura_documentos.dominio.nota_fiscal import (
    ItemDaNota,
    Leitura,
    LinhaLida,
    NotaLida,
)

# valor com duas casas: "1.008,55", "28,84", "34.99"
_DINHEIRO = re.compile(r"(?<![\d.,])\d{1,3}(?:\.\d{3})*[.,]\d{2}(?![\d.,]*\d)")
_QUANTIDADE_DECIMAL = re.compile(r"(?<![\d.,])(\d{1,4})[.,](\d{3})(?![\d])")
_UNIDADE = re.compile(
    r"\b(UN|UND|UNID|KG|G|L|ML|FR|CX|PC|PCT|PCE|LT|M)X?\b", re.IGNORECASE
)
# quantidade com duas ou três casas logo antes da unidade ("1,00 UN", "0,606 KG", "1,000 UnX")
_QUANTIDADE_COM_UNIDADE = re.compile(
    r"(?<![\d.,])(\d{1,4})[.,](\d{2,3})\s*(?:UN|UND|UNID|KG|FR|CX|PC|PCT|PCE|L|ML)X?\b",
    re.IGNORECASE,
)
# início de item: número do item (opcional) e código, seguidos da descrição
_INICIO_DE_ITEM = re.compile(
    r"^\s*(?:\d{1,4}\s+)?(\d{3,14})\s+(?P<resto>[A-Za-zÀ-ú&#].*)$"
)
_CABECALHO = re.compile(r"descri[cç][aã]o|^\s*(item|#)\s*\|?\s*c[oó]d", re.IGNORECASE)
_RODAPE = re.compile(
    r"q(?:td|tde)\.?\s*total|valor\s+(?:a\s+)?pagar|valor\s+total|total\s+r\$",
    re.IGNORECASE,
)
_DESCONTO = re.compile(r"desconto", re.IGNORECASE)
_A_PAGAR = re.compile(r"a\s+pagar|valor\s+pagar|^\s*total\s+r\$", re.IGNORECASE)
_VALOR_TOTAL = re.compile(r"valor\s+total(?!\s+desconto)", re.IGNORECASE)
_DESCONTOS_DOCUMENTO = re.compile(
    r"^\s*(?:valor\s+total\s+)?descontos?\s*r?\$?", re.IGNORECASE
)
_CNPJ = re.compile(r"(?<!\d)(\d{2})\D?(\d{3})\D?(\d{3})\D?(\d{4})\D?(\d{2})(?!\d)")
_DATA = re.compile(r"(?<!\d)(\d{2})/(\d{2})/(\d{4}|\d{2})(?!\d)")


def centavos(texto: str) -> int:
    """Valor em centavos de um texto com duas casas decimais ("1.008,55" → 100855)."""
    return int(re.sub(r"\D", "", texto))


def _valores(texto: str) -> list[int]:
    return [centavos(m.group()) for m in _DINHEIRO.finditer(texto)]


def _quantidade(texto: str) -> Decimal | None:
    """Quantidade com três casas ("0,405") ou inteira antes de unidade ou de valores."""
    if encontrada := _QUANTIDADE_DECIMAL.search(texto):
        try:
            return Decimal(f"{encontrada.group(1)}.{encontrada.group(2)}")
        except InvalidOperation:
            return None
    sem_valores = _DINHEIRO.sub(" ", texto)
    if inteira := re.search(
        r"(?<![\w.,])(\d{1,3})\s*(?:X\s*)?(?:UN|UND|UNID|KG|FR|CX|PC|PCT|PCE)?\s*(?:X\s*)?$",
        sem_valores.strip(),
    ):
        return Decimal(inteira.group(1))
    return None


def _unidade(texto: str) -> str | None:
    encontrada = _UNIDADE.search(_DINHEIRO.sub(" ", texto))
    return encontrada.group(1).upper() if encontrada else None


def _separar_descricao(resto: str) -> tuple[str, str]:
    """Separa a descrição dos números do fim da linha (quantidade, unidade e valores)."""
    primeiro_valor = _DINHEIRO.search(resto)
    if not primeiro_valor:
        return resto.strip(), ""
    antes = resto[: primeiro_valor.start()]
    # recua a quantidade e a unidade que vêm logo antes do primeiro valor
    corte = re.search(
        r"\s(?:\d{1,4}(?:[.,]\d{3})?)\s*(?:X\s*)?(?:UN|UND|UNID|KG|FR|CX|PC|PCT|PCE|L|ML)?\s*(?:X\s*)?$",
        antes,
        re.IGNORECASE,
    )
    inicio_numeros = corte.start() if corte else len(antes)
    return resto[:inicio_numeros].strip(" :"), resto[inicio_numeros:]


def _preencher_valores(item: ItemDaNota, trecho: str) -> None:
    """Quantidade, unidade, preço unitário e valor do item a partir dos números do trecho."""
    # a quantidade com casas decimais ("1,00 UN") parece dinheiro: sai antes dos valores
    if com_unidade := _QUANTIDADE_COM_UNIDADE.search(trecho):
        item.quantidade = Decimal(f"{com_unidade.group(1)}.{com_unidade.group(2)}")
        trecho = trecho[: com_unidade.start()] + " " + trecho[com_unidade.end() - 2 :]
        item.unidade = item.unidade or _unidade(com_unidade.group(0))
    valores = _valores(trecho)
    if not valores:
        return
    item.valor_total_centavos = valores[-1]
    if len(valores) >= 2:
        # "1,000 UN X 196,79 21,65 196,79": o preço vem logo depois do X; sem X, é o penúltimo
        depois_do_x = re.search(
            r"\bX\s*(" + _DINHEIRO.pattern + ")", trecho, re.IGNORECASE
        )
        item.preco_unitario_centavos = (
            centavos(depois_do_x.group(1)) if depois_do_x else valores[-2]
        )
    item.quantidade = item.quantidade or _quantidade(_DINHEIRO.sub(" ", trecho) + " ")
    if item.quantidade is None:
        item.quantidade = _quantidade(trecho)
    item.unidade = item.unidade or _unidade(trecho)
    _separar_desconto_embutido(item)


def _separar_desconto_embutido(item: ItemDaNota) -> None:
    """Coluna "VlTotal" já com desconto: guarda o bruto e o desconto à parte.

    Ex.: "AMATO 50MG 1,00 UN 78,16 66,44" vira valor 78,16 e desconto 11,72. Só quando
    quantidade × preço passa do valor impresso por mais de 1 centavo (arredondamento).
    """
    if None in (
        item.quantidade,
        item.preco_unitario_centavos,
        item.valor_total_centavos,
    ):
        return
    bruto = int((item.quantidade * item.preco_unitario_centavos).quantize(Decimal(1)))
    if bruto - item.valor_total_centavos > 1 and not item.desconto_centavos:
        item.desconto_centavos = bruto - item.valor_total_centavos
        item.valor_total_centavos = bruto


def _confianca(linhas: list[LinhaLida], descricao: str) -> float | None:
    """Menor confiança entre as palavras da descrição (3 letras ou mais).

    O limite de 0,90 foi calibrado assim no benchmark: a confiança dos códigos e dos
    valores não separa leitura certa de errada. Sem a confiança por palavra, usa a da linha.
    """
    termos = {t for t in descricao.split() if len(t) >= 3}
    valores = [
        confianca
        for linha in linhas
        for palavra, confianca in linha.palavras
        if palavra in termos
    ]
    if not valores:
        valores = [linha.confianca for linha in linhas if linha.confianca is not None]
    return min(valores) if valores else None


def interpretar(leitura: Leitura) -> NotaLida:
    """Monta a nota a partir das linhas do OCR, só com regras (sem LLM)."""
    linhas = list(leitura.linhas)
    inicio = next(
        (i + 1 for i, linha in enumerate(linhas) if _CABECALHO.search(linha.texto)), 0
    )
    itens: list[ItemDaNota] = []
    linhas_do_item: list[LinhaLida] = []
    fim = len(linhas)

    def fechar_item() -> None:
        if itens and linhas_do_item:
            itens[-1].confianca = _confianca(linhas_do_item, itens[-1].descricao)

    for indice in range(inicio, len(linhas)):
        linha = linhas[indice]
        texto = linha.texto
        if _RODAPE.search(texto) and not _INICIO_DE_ITEM.match(texto):
            fim = indice
            break
        if encontrado := _INICIO_DE_ITEM.match(texto):
            fechar_item()
            descricao, numeros = _separar_descricao(encontrado.group("resto"))
            item = ItemDaNota(descricao=descricao)
            if numeros:
                _preencher_valores(item, numeros)
            itens.append(item)
            linhas_do_item = [linha]
            continue
        if not itens:
            continue
        item = itens[-1]
        linhas_do_item.append(linha)
        if _DESCONTO.search(texto):
            # "Desconto: 31,01 Subtotal: 161,58" ou "Desconto sobre item -4,04"
            depois = texto[_DESCONTO.search(texto).end() :]
            valores = _valores(depois)
            if valores:
                item.desconto_centavos += valores[0]
        elif re.match(r"^\s*(De|Valor\s+L[ií]quido)\b", texto, re.IGNORECASE):
            continue  # "De: 30,13 Por: 28,70": preço de tabela, não é o valor do item
        elif _valores(texto) and item.valor_total_centavos is None:
            _preencher_valores(item, texto)
        elif item.valor_total_centavos is None and re.search(r"[A-Za-z]{2}", texto):
            # descrição quebrada em duas linhas ("SUSP GN-" / "PRATI+")
            descricao, numeros = _separar_descricao(texto)
            item.descricao = f"{item.descricao} {descricao}".strip()
            if numeros:
                _preencher_valores(item, numeros)
    fechar_item()

    nota = NotaLida(itens=itens, mecanismo=leitura.mecanismo)
    _ler_rodape(nota, linhas[fim:])
    _ler_cabecalho(nota, linhas[: max(inicio - 1, 0)] or linhas[:8])
    nota.data_emissao = _data_de_emissao(linhas)
    return nota


def _ler_rodape(nota: NotaLida, linhas: list[LinhaLida]) -> None:
    for linha in linhas:
        texto = linha.texto
        valores = _valores(texto)
        if not valores:
            continue
        if _A_PAGAR.search(texto) and nota.total_centavos is None:
            nota.total_centavos = valores[-1]
        elif (
            _DESCONTOS_DOCUMENTO.search(texto) and not nota.desconto_documento_centavos
        ):
            nota.desconto_documento_centavos = valores[-1]
    if nota.total_centavos is None:
        for linha in linhas:
            if _VALOR_TOTAL.search(linha.texto) and (valores := _valores(linha.texto)):
                nota.total_centavos = valores[-1]
                break


def _ler_cabecalho(nota: NotaLida, linhas: list[LinhaLida]) -> None:
    for linha in linhas:
        if nota.cnpj_emitente is None and (cnpj := _CNPJ.search(linha.texto)):
            nota.cnpj_emitente = "".join(cnpj.groups())
    # as primeiras linhas trazem o nome da loja; servem para a categoria (RN32)
    nota.razao_social = " ".join(linha.texto for linha in linhas[:4]).strip() or None


def _data_de_emissao(linhas: list[LinhaLida]) -> date | None:
    """Data da emissão: a da linha com "Emiss" ou, sem ela, a primeira data válida."""
    candidatas = sorted(
        linhas,
        key=lambda linha: 0 if re.search(r"emiss", linha.texto, re.IGNORECASE) else 1,
    )
    for linha in candidatas:
        for dia, mes, ano in _DATA.findall(linha.texto):
            ano_completo = int(ano) + (2000 if len(ano) == 2 else 0)
            try:
                return date(ano_completo, int(mes), int(dia))
            except ValueError:
                continue
    return None
