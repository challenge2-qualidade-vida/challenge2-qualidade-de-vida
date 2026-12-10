"""Caso de uso do Recibaldo (spec 93): leitura, fallback, LLM, resposta, revisão e gasto."""

from datetime import date
from pathlib import Path

import pytest

from economia.compartilhado.mascaramento import mascarar_documento
from economia.leitura_documentos.aplicacao.ler_nota_fiscal import (
    AcaoDeRevisaoInvalida,
    LerNotaFiscal,
    aplicar_revisao,
    combinacoes_para_receita,
    nota_de_dict,
    nota_para_dict,
)
from economia.leitura_documentos.aplicacao.portas_leitura import LeituraDaImagem
from economia.leitura_documentos.dominio.nota_fiscal import (
    CategoriaDoEstabelecimento,
    ItemDaNota,
    MecanismoDeLeitura,
    MotivoDeRevisao,
    NotaLida,
    SituacaoDoItem,
)
from economia.leitura_documentos.infraestrutura.estruturador_llm import (
    EstruturadorOllama,
)
from tests.leitura_documentos.textos_de_notas import (
    FARMACIA_COM_CHOCOLATE,
    FARMACIA_SEM_ALIMENTO,
    MERCADO,
    leitura,
)

FOTO = Path("nota.jpg")
PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"


class Leitor:
    def __init__(self, texto: str, confianca: float = 0.95) -> None:
        self.texto, self.confianca = texto, confianca

    def ler(self, caminho):
        return LeituraDaImagem(leitura(self.texto, self.confianca), pagina="página")


class Fallback:
    def __init__(self, texto: str) -> None:
        self.texto = texto
        self.paginas = []

    def ler_pagina(self, pagina):
        self.paginas.append(pagina)
        return leitura(self.texto)


class Receitas:
    def __init__(self, encontra_a_partir_de: int = 0) -> None:
        self.perguntas: list[str] = []
        self.encontra_a_partir_de = encontra_a_partir_de

    def responder(self, pergunta):
        self.perguntas.append(pergunta)
        if len(self.perguntas) <= self.encontra_a_partir_de:
            return None
        return f"receita para: {pergunta}"


class Gastos:
    def __init__(self) -> None:
        self.somas = []

    def somar(self, identificador, ano_mes, categoria, valor_centavos):
        self.somas.append((identificador, ano_mes, categoria, valor_centavos))
        return sum(s[3] for s in self.somas)


def _caso(leitor, fallback=None, estruturador=None, receitas=None, gastos=None):
    return LerNotaFiscal(leitor, fallback, estruturador, receitas)


def test_foto_ilegivel_pede_outra_foto():
    resultado = _caso(Leitor(MERCADO, confianca=0.62)).executar(FOTO, "receita")
    assert resultado.status == "foto_ilegivel"
    assert resultado.nota is None
    assert "Envie outra foto" in resultado.resposta


def test_mercado_com_receita_e_gasto_do_mes():
    receitas, gastos = Receitas(), Gastos()
    caso = _caso(Leitor(MERCADO), receitas=receitas, gastos=gastos)
    resultado = caso.executar(FOTO, "O que posso cozinhar com isso e arroz?", PESSOA)

    resultado = caso.responder(
        resultado.nota,
        "O que posso cozinhar com isso e arroz?",
        identificador=PESSOA,
        documento_id="documento-mercado",
    )
    assert resultado.tipo_de_resposta == "receita"
    assert receitas.perguntas[0].startswith("Que receita posso fazer com tomate")
    assert resultado.resposta.startswith("receita para:")
    assert resultado.nota.categoria is CategoriaDoEstabelecimento.MERCADO
    assert resultado.status == "concluido"
    assert gastos.somas == []
    assert resultado.gasto_do_mes is None
    assert resultado.evento is not None
    assert resultado.evento.total_centavos == 3606
    assert resultado.evento.categoria == "mercado"
    assert resultado.evento.revisada_pela_pessoa is False


def test_receita_tenta_outras_combinacoes_antes_de_desistir():
    receitas = Receitas(encontra_a_partir_de=2)
    resultado = _caso(Leitor(MERCADO), receitas=receitas).executar(FOTO, "uma receita")
    assert len(receitas.perguntas) == 3
    assert resultado.resposta.startswith("receita para:")


def test_receita_nao_encontrada_nao_inventa():
    receitas = Receitas(encontra_a_partir_de=99)
    resultado = _caso(Leitor(MERCADO), receitas=receitas).executar(FOTO, "uma receita")
    assert "não encontrei na base de conhecimento receitas" in resultado.resposta


def test_miau_ricio_fora_do_ar():
    class Quebrado:
        def responder(self, pergunta):
            raise RuntimeError("Qdrant fora do ar")

    resultado = _caso(Leitor(MERCADO), receitas=Quebrado()).executar(FOTO, "receita")
    assert "não consegui buscar as receitas" in resultado.resposta


def test_sem_miau_ricio():
    resultado = _caso(Leitor(MERCADO)).executar(FOTO, "receita")
    assert resultado.resposta == "As receitas estão indisponíveis no momento."


def test_farmacia_com_alimento_fica_aguardando_confirmacao():
    resultado = _caso(Leitor(FARMACIA_COM_CHOCOLATE), receitas=Receitas()).executar(
        FOTO, "Quero uma receita", PESSOA
    )
    assert resultado.status == "revisao_pendente"
    assert resultado.tipo_de_resposta == "confirmar_alimentos"
    assert resultado.alimentos == ["CHOC PRESTIGIO 33G"]


def test_fallback_completa_o_cnpj_ilegivel():
    sem_cnpj = MERCADO.replace("CNPJ.02.660.007/0001-65", "CNRJ.02.60.007/000-5")
    fallback = Fallback(MERCADO)
    resultado = _caso(Leitor(sem_cnpj), fallback=fallback).executar(
        FOTO, "quanto gastei?"
    )
    assert fallback.paginas == ["página"]
    assert resultado.nota.cnpj_emitente == "02660007000165"


def test_fallback_troca_os_itens_quando_fecha_a_soma():
    errado = MERCADO.replace("0,606 N6r 34.99 21,20", "0,606 N6r 34.99 27,20")
    resultado = _caso(Leitor(errado), fallback=Fallback(MERCADO)).executar(
        FOTO, "total?"
    )
    assert resultado.nota.itens[4].valor_total_centavos == 2120
    assert resultado.nota.motivos == []


def test_leituras_divergentes_quando_nenhuma_fecha():
    errado = MERCADO.replace("Valor a Pagar RS 36,06", "Valor a Pagar RS 99,99")
    outro = errado.replace("0,636 KG 5,49 3,49", "0,636 KG 5,49 3,40")
    resultado = _caso(Leitor(errado), fallback=Fallback(outro)).executar(FOTO, "total?")
    repolho = resultado.nota.itens[5]
    assert MotivoDeRevisao.LEITURAS_DIVERGENTES in repolho.motivos
    assert MotivoDeRevisao.SOMA_NAO_FECHA in resultado.nota.motivos


class Estruturador:
    def __init__(self, nota):
        self.nota, self.textos = nota, []

    def estruturar(self, texto):
        self.textos.append(texto)
        return self.nota


def test_llm_so_fica_se_a_conta_dele_fechar():
    sem_itens = "LR COMERCIAL DE ALIMENTOS LTDA\nItem Descricao\nsem leitura\nValor a Pagar RS 36,06"
    boa = NotaLida(
        itens=[ItemDaNota("ARROZ", valor_total_centavos=3606)],
        mecanismo=MecanismoDeLeitura.LLM,
    )
    resultado = _caso(Leitor(sem_itens), estruturador=Estruturador(boa)).executar(
        FOTO, "x"
    )
    assert resultado.nota.mecanismo is MecanismoDeLeitura.LLM
    assert resultado.nota.itens[0].descricao == "ARROZ"

    ruim = NotaLida(itens=[ItemDaNota("ARROZ", valor_total_centavos=100)])
    resultado = _caso(Leitor(sem_itens), estruturador=Estruturador(ruim)).executar(
        FOTO, "x"
    )
    assert resultado.nota.mecanismo is MecanismoDeLeitura.OCR


def test_llm_fora_do_ar_mantem_a_leitura_por_regras():
    class Quebrado:
        def estruturar(self, texto):
            raise ConnectionError("Ollama fora do ar")

    texto = MERCADO.replace("Valor a Pagar RS 36,06", "Valor a Pagar RS 99,99")
    resultado = _caso(Leitor(texto), estruturador=Quebrado()).executar(FOTO, "x")
    assert len(resultado.nota.itens) == 6


def test_evento_com_mes_presumido_independe_do_registro_financeiro():
    sem_data = FARMACIA_SEM_ALIMENTO.replace("07/02/2019 15:33:34", "")
    gastos = Gastos()

    caso = _caso(Leitor(sem_data), gastos=gastos)
    resultado = caso.executar(FOTO, "receita", PESSOA)
    resultado = caso.responder(
        resultado.nota,
        "receita",
        identificador=PESSOA,
        documento_id="documento-farmacia",
    )

    hoje = date.today()

    assert resultado.status == "concluido"
    assert resultado.evento is not None
    assert resultado.evento.mes == f"{hoje.year:04d}-{hoje.month:02d}"
    assert resultado.evento.mes_presumido is True
    assert gastos.somas == []
    assert resultado.gasto_do_mes is None

    class Quebrado:
        def somar(self, *args):
            raise ConnectionError("PostgreSQL fora do ar")

    caso = _caso(Leitor(sem_data), gastos=Quebrado())
    resultado = caso.executar(FOTO, "x", PESSOA)
    resultado = caso.responder(
        resultado.nota,
        "x",
        identificador=PESSOA,
        documento_id="documento-farmacia-2",
    )

    assert resultado.status == "concluido"
    assert resultado.evento is not None
    assert resultado.evento.mes_presumido is True
    assert resultado.gasto_do_mes is None


def test_sem_identificador_nao_soma_gasto():
    gastos = Gastos()
    _caso(Leitor(FARMACIA_SEM_ALIMENTO), gastos=gastos).executar(FOTO, "x")
    assert gastos.somas == []


# --- revisão -----------------------------------------------------------------------


def _nota_para_revisar():
    return NotaLida(
        itens=[
            ItemDaNota(
                "CENDURA KG",
                valor_total_centavos=66,
                alimento=True,
                situacao=SituacaoDoItem.A_CONFIRMAR,
                motivos=[MotivoDeRevisao.CONFIANCA_BAIXA],
            ),
            ItemDaNota("SACOLA", valor_total_centavos=25),
        ],
        total_centavos=91,
    )


def test_revisao_confirma_corrige_e_remove():
    nota, aprovados = aplicar_revisao(
        _nota_para_revisar(),
        [
            {
                "indice": 0,
                "acao": "corrigir",
                "descricao": "CENOURA KG",
                "valor_total_centavos": 70,
            },
            {"indice": 1, "acao": "remover"},
        ],
    )
    assert aprovados is True
    assert [i.descricao for i in nota.itens] == ["CENOURA KG"]
    assert nota.itens[0].valor_total_centavos == 70
    assert nota.itens[0].situacao is SituacaoDoItem.CONFIRMADO
    assert nota.motivos == []
    # o total é recalculado a partir dos itens: 70, e não 91 (66 + 25) do OCR
    assert nota.total_centavos == 70


def test_revisao_corrigir_valor_recalcula_total():
    nota, _ = aplicar_revisao(
        _nota_para_revisar(),
        [{"indice": 0, "acao": "corrigir", "valor_total_centavos": 100}],
    )
    assert nota.total_centavos == 125  # 100 + 25


def test_revisao_remover_item_recalcula_total():
    nota, _ = aplicar_revisao(
        _nota_para_revisar(),
        [{"indice": 1, "acao": "remover"}],
    )
    assert nota.total_centavos == 66


def test_revisao_confirmar_sem_mudar_valor_mantem_total():
    nota, _ = aplicar_revisao(
        _nota_para_revisar(),
        [{"indice": 0, "acao": "confirmar"}, {"indice": 1, "acao": "confirmar"}],
    )
    assert nota.total_centavos == 91


@pytest.mark.parametrize(
    "acao",
    [
        {"indice": 9, "acao": "confirmar"},
        {"indice": 0, "acao": "apagar"},
        {"indice": 0, "acao": "corrigir", "valor_total_centavos": -1},
    ],
)
def test_revisao_invalida(acao):
    with pytest.raises(AcaoDeRevisaoInvalida):
        aplicar_revisao(_nota_para_revisar(), [acao])


def test_serializacao_ida_e_volta():
    caso = _caso(Leitor(MERCADO))
    nota = caso.executar(FOTO, "x").nota
    dados = nota_para_dict(nota)
    de_volta = nota_de_dict(dados)
    assert nota_para_dict(de_volta) == dados
    assert dados["itens"][4]["quantidade"] == "0.606"


def test_combinacoes_para_receita():
    assert combinacoes_para_receita(["a"]) == [["a"]]
    combinacoes = combinacoes_para_receita(["a", "b", "c", "d"])
    assert combinacoes[0] == ["a", "b", "c", "d"]
    assert ["b", "c", "d"] in combinacoes
    assert len(combinacoes) <= 8


# --- estruturador com LLM ------------------------------------------------------------


class Prompts:
    def ler(self, agente, referencia):
        assert agente == "recibaldo"

        class Lido:
            texto = "Organize os itens da nota em JSON."

        return Lido()


class LLM:
    def __init__(self, resposta):
        self.resposta = resposta

    def gerar_json(self, sistema, mensagem, esquema):
        return self.resposta


def test_estruturador_converte_valores_impressos_sem_calcular():
    llm = LLM(
        {
            "itens": [
                {
                    "descricao": "PEITO BOVINO KG",
                    "quantidade": "0,606",
                    "preco_unitario": "34,99",
                    "valor_total": "21,20",
                    "desconto": "1,00",
                },
                {"descricao": "  "},
            ],
            "valor_a_pagar": "1.008,55",
        }
    )
    nota = EstruturadorOllama(llm, Prompts()).estruturar("texto")
    assert len(nota.itens) == 1
    item = nota.itens[0]
    assert (item.preco_unitario_centavos, item.valor_total_centavos) == (3499, 2120)
    assert item.desconto_centavos == 100
    assert str(item.quantidade) == "0.606"
    assert nota.total_centavos == 100855
    assert nota.mecanismo is MecanismoDeLeitura.LLM


def test_estruturador_com_resposta_fora_do_formato():
    assert EstruturadorOllama(LLM({"itens": "nada"}), Prompts()).estruturar("x") is None


# --- mascaramento do texto de documentos (RN30) ----------------------------------------


def test_mascarar_documento():
    texto = (
        "CONSUMIDOR-CPF: 123.456.789-09\nFULANO DE TAL\n"
        "CPF: 123.***.***-09\nAgência\n0001\nCódigo do boleto 846400000044191802962 0240\n"
        "OLAFULANO, SEJA BEM-VINDO\nCNPJ: 61.585.865/0392-87\nVALOR TOTAL R$ 41,75"
    )
    mascarado = mascarar_documento(texto)
    for dado in ("123.456.789-09", "FULANO", "0001", "846400000044191802962"):
        assert dado not in mascarado
    assert "61.585.865/0392-87" in mascarado
    assert "41,75" in mascarado
