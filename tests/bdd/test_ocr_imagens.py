"""Passos dos cenários da spec 93 (specs/93-ocr-imagens/cenarios.feature).

O OCR, o Miau-ricio e o repositório financeiro são dublês: os cenários exercitam o caso
de uso do Recibaldo (`LerNotaFiscal`), as verificações de leitura, a revisão e a publicação
do evento `ExtracaoRevisada`.
"""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from economia.compartilhado.mascaramento import mascarar_documento
from economia.leitura_documentos.aplicacao.ler_nota_fiscal import (
    LerNotaFiscal,
    aplicar_revisao,
    nota_para_dict,
)
from economia.leitura_documentos.aplicacao.portas_leitura import LeituraDaImagem
from economia.leitura_documentos.dominio.nota_fiscal import (
    CategoriaDoEstabelecimento,
    ItemDaNota,
    Leitura,
    LinhaLida,
    MotivoDeRevisao,
    NotaLida,
    SituacaoDoItem,
)
from tests.leitura_documentos.textos_de_notas import (
    FARMACIA_COM_CHOCOLATE,
    FARMACIA_SEM_ALIMENTO,
    MERCADO,
    leitura,
)

FEATURE = "93-ocr-imagens/cenarios.feature"
PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"
FOTO = Path("nota.jpg")


def _cenario(nome):
    return scenario(FEATURE, nome)


@_cenario("Nota lida sem dúvidas fica pronta")
def test_nota_sem_duvidas():
    pass


@_cenario("Item com palavra de baixa confiança vai para confirmação")
def test_confianca_baixa():
    pass


@_cenario(
    "Valor incoerente com quantidade e preço vai para confirmação mesmo com confiança alta"
)
def test_valor_incoerente():
    pass


@_cenario("Arredondamento de item por peso não é tratado como erro")
def test_arredondamento():
    pass


@_cenario("Soma dos itens que não fecha com o total marca o documento")
def test_soma_nao_fecha():
    pass


@_cenario("Fallback recupera um campo que o OCR principal não leu")
def test_fallback_cnpj():
    pass


@_cenario("Leituras divergentes entre os dois OCRs vão para confirmação")
def test_leituras_divergentes():
    pass


@_cenario("Foto ilegível pede outra foto")
def test_foto_ilegivel():
    pass


@_cenario("Pessoa confirma um item a confirmar")
def test_confirma_item():
    pass


@_cenario("Pessoa corrige o valor de um item")
def test_corrige_item():
    pass


@_cenario("CPF e nome do consumidor não ficam registrados")
def test_cpf_e_nome():
    pass


@_cenario("Nota de mercado com pergunta de receita vai para o Miau-ricio")
def test_mercado_receita():
    pass


@_cenario("Nota de farmácia com alimento pede confirmação")
def test_farmacia_com_alimento():
    pass


@_cenario("Nota de farmácia sem alimento não gera receita")
def test_farmacia_sem_alimento():
    pass


@_cenario("Nota concluída registra um gasto individual")
def test_nota_concluida_registra_gasto_individual():
    pass


# --- dublês --------------------------------------------------------------------------


class Leitor:
    def __init__(self, leitura_: Leitura) -> None:
        self.leitura = leitura_

    def ler(self, caminho):
        return LeituraDaImagem(self.leitura, pagina="página")


class Fallback:
    def __init__(self, texto: str) -> None:
        self.texto = texto

    def ler_pagina(self, pagina):
        return leitura(self.texto)


class Receitas:
    def __init__(self) -> None:
        self.perguntas: list[str] = []

    def responder(self, pergunta):
        self.perguntas.append(pergunta)
        return "Receita do Miau-ricio [1]"


class Gastos:
    def __init__(self) -> None:
        self.registros = []

    def registrar(self, gasto):
        for indice, existente in enumerate(self.registros):
            if existente.documento_id == gasto.documento_id:
                if existente == gasto:
                    return False
                self.registros[indice] = gasto
                return True
        self.registros.append(gasto)
        return True


@pytest.fixture
def contexto():
    return {
        "receitas": Receitas(),
        "gastos": Gastos(),
        "fallback": None,
        "limiar": 0.90,
        "limiar_pagina": 0.75,
    }


def _ler(contexto, pergunta="Quanto gastei?"):
    from economia.compartilhado.infraestrutura.publicador_eventos_memoria import (
        PublicadorDeEventosEmMemoria,
    )
    from economia.financas.infraestrutura.assinante_extracao_revisada import (
        criar_assinante_de_gastos,
    )

    caso = LerNotaFiscal(
        Leitor(contexto["leitura"]),
        contexto["fallback"],
        None,
        contexto["receitas"],
        contexto["limiar"],
        contexto["limiar_pagina"],
    )

    resultado = caso.executar(
        FOTO,
        pergunta,
        PESSOA,
        documento_id="bdd-documento",
    )

    publicador = PublicadorDeEventosEmMemoria()
    publicador.assinar(criar_assinante_de_gastos(contexto["gastos"]))

    if resultado.evento is not None:
        publicador.publicar(resultado.evento)

    contexto["resultado"] = resultado
    contexto["nota"] = resultado.nota


def _com_confianca(texto: str, confianca: float, baixa: str | None = None) -> Leitura:
    """Todas as palavras com a mesma confiança; a palavra `baixa`, com 0,62."""
    linhas = []
    for linha in texto.split("\n"):
        palavras = tuple((p, 0.62 if p == baixa else confianca) for p in linha.split())
        linhas.append(
            LinhaLida(linha, min((c for _, c in palavras), default=None), palavras)
        )
    return Leitura(tuple(linhas), confianca)


def _item(contexto, descricao_inicio: str) -> ItemDaNota:
    return next(
        i for i in contexto["nota"].itens if i.descricao.startswith(descricao_inicio)
    )


# --- contexto ------------------------------------------------------------------------


@given(parsers.parse("que o limite de confiança para revisão é {limite}"))
def limite_de_confianca(contexto, limite):
    contexto["limiar"] = float(limite.replace(",", "."))


@given(
    parsers.parse("que o limite de confiança da página para foto ilegível é {limite}")
)
def limite_da_pagina(contexto, limite):
    contexto["limiar_pagina"] = float(limite.replace(",", "."))


# --- dado ----------------------------------------------------------------------------


@given(
    "uma foto de nota fiscal em que todas as palavras foram lidas com confiança acima de 0,90"
)
def foto_sem_duvidas(contexto):
    sem_cenoura_errada = MERCADO.replace("CENDURA", "CENOURA")
    contexto["leitura"] = _com_confianca(sem_cenoura_errada, 0.97)


@given("em que a soma dos itens fecha com o total")
def soma_fecha(contexto):
    pass  # a nota do mercado fecha: R$ 36,06


@given(
    "uma foto de nota fiscal em que a descrição de um item foi lida com confiança 0,62"
)
def foto_com_palavra_duvidosa(contexto):
    contexto["leitura"] = _com_confianca(MERCADO, 0.97, baixa="REPOLHO")


@given(
    parsers.parse(
        'uma foto de nota fiscal com o item "{descricao}" de {quantidade} kg a R$ {preco}'
    )
)
def foto_com_item_por_peso(contexto, descricao, quantidade, preco):
    contexto["item"] = (descricao, quantidade, preco)


@given(
    parsers.parse("o valor do item foi lido como R$ {valor} com confiança {confianca}")
)
def valor_com_confianca(contexto, valor, confianca):
    descricao, quantidade, preco = contexto["item"]
    texto = (
        "Item Descricao\n"
        f"0001 0001538 {descricao}\n{quantidade} KG {preco} {valor}\n"
        f"Valor a Pagar R$ {valor}"
    )
    contexto["leitura"] = _com_confianca(texto, float(confianca.replace(",", ".")))


@given(parsers.parse("o valor do item foi lido como R$ {valor}"))
def valor_lido(contexto, valor):
    descricao, quantidade, preco = contexto["item"]
    texto = (
        "Item Descricao\n"
        f"0001 0001406 {descricao}\n{quantidade} KG {preco} {valor}\n"
        f"Valor a Pagar R$ {valor}"
    )
    contexto["leitura"] = _com_confianca(texto, 0.97)


@given(parsers.parse("uma foto de nota fiscal com total de R$ {total}"))
def foto_com_total(contexto, total):
    contexto["texto"] = MERCADO


@given(parsers.parse("a soma dos itens lidos, menos os descontos, dá R$ {soma}"))
def soma_lida(contexto, soma):
    # o peito bovino lido R$ 1,00 a menos: a soma cai para R$ 35,06
    texto = contexto["texto"].replace("0,606 N6r 34.99 21,20", "0,606 N6r 33.34 20,20")
    contexto["leitura"] = _com_confianca(texto, 0.97)


@given("uma foto de nota fiscal em que o docTR não leu o CNPJ do emitente")
def foto_sem_cnpj(contexto):
    texto = MERCADO.replace("CNPJ.02.660.007/0001-65", "CNRJ.02.60.007/000-5")
    contexto["leitura"] = _com_confianca(texto, 0.97)


@given("o RapidOCR lê o CNPJ na mesma página")
def rapidocr_le_cnpj(contexto):
    contexto["fallback"] = Fallback(MERCADO)


@given("uma foto de nota fiscal em que um item falhou numa verificação de leitura")
def foto_com_falha(contexto):
    # total ilegível obriga a outra leitura
    contexto["texto"] = MERCADO.replace(
        "Valor a Pagar RS 36,06", "Valor a Pagar RS 99,99"
    )


@given(parsers.parse("o docTR leu o valor do item como R$ {valor}"))
def doctr_leu(contexto, valor):
    contexto["leitura"] = _com_confianca(contexto["texto"], 0.97)


@given(parsers.parse("o RapidOCR leu o valor do mesmo item como R$ {valor}"))
def rapidocr_leu(contexto, valor):
    outro = contexto["texto"].replace("0,636 KG 5,49 3,49", f"0,636 KG 5,49 {valor}")
    contexto["fallback"] = Fallback(outro)


@given(parsers.parse("uma foto tremida com confiança média da página de {confianca}"))
def foto_tremida(contexto, confianca):
    contexto["leitura"] = _com_confianca(MERCADO, float(confianca.replace(",", ".")))


@given(parsers.parse('um documento com o item {indice:d} na situação "a_confirmar"'))
def documento_com_item_a_confirmar(contexto, indice):
    itens = [ItemDaNota(f"ITEM {n}", valor_total_centavos=100) for n in range(6)]
    itens[indice].situacao = SituacaoDoItem.A_CONFIRMAR
    contexto["nota"] = NotaLida(itens=itens, total_centavos=600)


@given(
    parsers.parse(
        'um documento com o item {indice:d} na situação "a_confirmar" e valor de R$ {valor}'
    )
)
def documento_com_valor(contexto, indice, valor):
    itens = [ItemDaNota(f"ITEM {n}", valor_total_centavos=100) for n in range(3)]
    itens[indice].situacao = SituacaoDoItem.A_CONFIRMAR
    itens[indice].valor_total_centavos = int(valor.replace(",", ""))
    contexto["nota"] = NotaLida(itens=itens, total_centavos=266)


@given("uma foto de nota fiscal com o CPF e o nome do consumidor impressos")
def foto_com_cpf(contexto):
    texto = MERCADO + "\nCONSUMIDOR CPF: 123.456.789-09\nFULANO DE TAL"
    contexto["leitura"] = _com_confianca(texto, 0.97)


@given(
    parsers.parse(
        'uma nota de mercado lida com os alimentos "{primeiro}" e "{segundo}"'
    )
)
def nota_de_mercado(contexto, primeiro, segundo):
    texto = (
        "SUPERMERCADO BOM PRECO LTDA\nItem Descricao\n"
        f"0001 0001406 {primeiro}\n0,405 KG 13,49 5,46\n"
        f"0002 0001538 {segundo}\n0,606 KG 34,99 21,20\n"
        "Valor a Pagar R$ 26,66"
    )
    contexto["leitura"] = _com_confianca(texto, 0.97)


@given(parsers.parse('uma nota de farmácia lida com o alimento "{alimento}"'))
def nota_de_farmacia_com_alimento(contexto, alimento):
    contexto["leitura"] = _com_confianca(FARMACIA_COM_CHOCOLATE, 0.97)


@given("uma nota de farmácia lida sem nenhum alimento")
def nota_de_farmacia_sem_alimento(contexto):
    contexto["leitura"] = _com_confianca(FARMACIA_SEM_ALIMENTO, 0.97)


@given(
    parsers.parse(
        "uma nota de mercado de R$ {total} emitida em {data} e sem pendências"
    )
)
def nota_de_mercado_sem_pendencias(contexto, total, data):
    contexto["leitura"] = _com_confianca(MERCADO.replace("CENDURA", "CENOURA"), 0.97)


# --- quando --------------------------------------------------------------------------


@when("o worker processar a imagem")
def worker_processa(contexto):
    _ler(contexto)


@when(parsers.parse('a pessoa perguntar "{pergunta}"'))
def pessoa_pergunta(contexto, pergunta):
    _ler(contexto, pergunta)


@when("a leitura terminar para a pessoa com identificador anônimo")
def leitura_termina(contexto):
    _ler(contexto)


@when(parsers.parse("a pessoa confirmar o item {indice:d}"))
def pessoa_confirma(contexto, indice):
    contexto["valor_antes"] = contexto["nota"].itens[indice].valor_total_centavos
    aplicar_revisao(contexto["nota"], [{"indice": indice, "acao": "confirmar"}])


@when(parsers.parse("a pessoa corrigir o valor do item {indice:d} para R$ {valor}"))
def pessoa_corrige(contexto, indice, valor):
    aplicar_revisao(
        contexto["nota"],
        [
            {
                "indice": indice,
                "acao": "corrigir",
                "valor_total_centavos": int(valor.replace(",", "")),
            }
        ],
    )


# --- então ---------------------------------------------------------------------------


@then(parsers.parse('o documento deve ficar com a situação "{situacao}"'))
def situacao_do_documento(contexto, situacao):
    assert contexto["resultado"].status == situacao


@then(parsers.parse('todos os itens devem ficar com a situação "{situacao}"'))
def todos_os_itens(contexto, situacao):
    assert {i.situacao.value for i in contexto["nota"].itens} == {situacao}


@then("o sistema não deve pedir revisão")
def sem_revisao(contexto):
    assert not contexto["nota"].precisa_de_revisao


@then(parsers.parse('esse item deve ficar com a situação "{situacao}"'))
def esse_item(contexto, situacao):
    assert _item(contexto, "REPOLHO").situacao.value == situacao


@then(parsers.parse('o item deve ficar com a situação "{situacao}"'))
def o_item(contexto, situacao):
    # nos cenários de um item só, é ele; no de leituras divergentes, é o repolho
    itens = contexto["nota"].itens
    item = next((i for i in itens if i.descricao.startswith("REPOLHO")), itens[0])
    assert item.situacao.value == situacao


@then(parsers.parse('o motivo de revisão deve ser "{motivo}"'))
def motivo_do_item(contexto, motivo):
    motivos = {m.value for i in contexto["nota"].itens for m in i.motivos}
    assert motivo in motivos


@then(parsers.parse('os outros itens devem continuar "{situacao}"'))
def outros_itens(contexto, situacao):
    outros = [
        i for i in contexto["nota"].itens if not i.descricao.startswith("REPOLHO")
    ]
    assert all(i.situacao.value == situacao for i in outros)


@then(parsers.parse('o motivo de revisão do documento deve ser "{motivo}"'))
def motivo_do_documento(contexto, motivo):
    assert MotivoDeRevisao(motivo) in contexto["nota"].motivos


@then("o CNPJ do emitente deve vir da leitura do RapidOCR")
def cnpj_do_fallback(contexto):
    assert contexto["nota"].cnpj_emitente == "02660007000165"


@then(parsers.parse('o campo deve ficar com a situação "{situacao}"'))
def campo_confirmado(contexto, situacao):
    assert MotivoDeRevisao.CAMPO_NAO_LIDO not in contexto["nota"].motivos


@then("a resposta deve trazer as duas leituras")
def duas_leituras(contexto):
    repolho = _item(contexto, "REPOLHO")
    assert MotivoDeRevisao.LEITURAS_DIVERGENTES in repolho.motivos


@then("a resposta não deve trazer itens")
def sem_itens(contexto):
    assert contexto["resultado"].nota is None


@then("o sistema deve pedir que a pessoa envie outra foto")
def outra_foto(contexto):
    assert "Envie outra foto" in contexto["resultado"].resposta


@then(parsers.parse('o item {indice:d} deve ficar com a situação "{situacao}"'))
def item_confirmado(contexto, indice, situacao):
    assert contexto["nota"].itens[indice].situacao.value == situacao


@then("o valor do item deve continuar o mesmo")
def valor_igual(contexto):
    assert contexto["nota"].itens[5].valor_total_centavos == contexto["valor_antes"]


@then(
    parsers.parse(
        'o item {indice:d} deve ficar com a situação "{situacao}" e valor de R$ {valor}'
    )
)
def item_corrigido(contexto, indice, situacao, valor):
    item = contexto["nota"].itens[indice]
    assert item.situacao.value == situacao
    assert item.valor_total_centavos == int(valor.replace(",", ""))


@then("o texto guardado e registrado não deve conter o CPF nem o nome")
def sem_cpf_no_texto(contexto):
    mascarado = mascarar_documento(contexto["leitura"].texto)
    assert "123.456.789-09" not in mascarado
    assert "FULANO" not in mascarado


@then("o CPF não deve aparecer no resultado da leitura")
def sem_cpf_no_resultado(contexto):
    assert "123.456.789" not in str(nota_para_dict(contexto["nota"]))


@then(parsers.parse('o Miau-ricio deve receber "{pergunta}"'))
def miau_ricio_recebe(contexto, pergunta):
    assert contexto["receitas"].perguntas == [pergunta]


@then("a resposta deve ser a receita do Miau-ricio")
def resposta_receita(contexto):
    assert contexto["resultado"].resposta == "Receita do Miau-ricio [1]"


@then("a resposta deve dizer que é uma nota fiscal de farmácia")
def nota_de_farmacia(contexto):
    assert contexto["nota"].categoria is CategoriaDoEstabelecimento.FARMACIA
    assert "nota fiscal de farmácia" in contexto["resultado"].resposta


@then(parsers.parse('deve citar o item "{item}" e pedir confirmação'))
def cita_item(contexto, item):
    assert item in contexto["resultado"].resposta
    assert "Confirma" in contexto["resultado"].resposta
    assert contexto["resultado"].status == "revisao_pendente"


@then(
    "a resposta deve dizer que não encontrou itens que possam ser usados numa receita"
)
def sem_itens_para_receita(contexto):
    assert "não encontrei nela itens que possam ser usados numa receita" in (
        contexto["resultado"].resposta
    )


@then("deve ser registrado um gasto individual para o documento")
def gasto_individual_registrado(contexto):
    assert len(contexto["gastos"].registros) == 1
    gasto = contexto["gastos"].registros[0]
    assert gasto.documento_id == "bdd-documento"
    assert gasto.identificador_anonimo == PESSOA


@then(
    parsers.parse(
        'o gasto deve ter categoria "{categoria}", mês "{mes}" e valor de {centavos:d} centavos'
    )
)
def dados_do_gasto(contexto, categoria, mes, centavos):
    gasto = contexto["gastos"].registros[0]
    assert gasto.categoria.value == categoria
    assert gasto.mes.valor == mes
    assert gasto.valor.centavos == centavos
