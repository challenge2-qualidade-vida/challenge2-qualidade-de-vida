"""Passos dos cenários da spec 125 (specs/125-gasto-do-mes-cifrao/cenarios.feature).

Os cenários exercitam o Cifrão com um repositório em memória: o registro do gasto
a partir do evento `ExtracaoRevisada`, a idempotência por documento, a separação
por pessoa/categoria/mês e a consulta mensal com histórico. Nada aqui precisa de
PostgreSQL, Redis ou API HTTP.
"""

import pytest
from pytest_bdd import given, scenario, then, when

from economia.compartilhado.eventos import ExtracaoRevisada
from economia.conversa.dominio.identificadores import IdentificadorAnonimo
from economia.financas.aplicacao.consultar_gasto_do_mes import ConsultarGastoDoMes
from economia.financas.aplicacao.registrar_gasto import RegistrarGasto
from economia.financas.dominio.gastos import Gasto
from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)
from economia.financas.infraestrutura.assinante_extracao_revisada import (
    criar_assinante_de_gastos,
)
from economia.leitura_documentos.aplicacao.ler_nota_fiscal import LerNotaFiscal
from economia.leitura_documentos.dominio.nota_fiscal import (
    ItemDaNota,
    NotaLida,
    SituacaoDoItem,
)

FEATURE = "125-gasto-do-mes-cifrao/cenarios.feature"
PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"
OUTRA_PESSOA = "123e4567-e89b-42d3-a456-426614174000"
MES = "2026-12"
MES_ANTERIOR = "2026-11"


def _cenario(nome):
    return scenario(FEATURE, nome)


@_cenario("Registrar o gasto de um documento revisado")
def test_registrar_gasto_de_documento_revisado():
    pass


@_cenario("Não registrar novamente um documento já registrado")
def test_nao_registrar_documento_ja_registrado():
    pass


@_cenario("Registrar documentos diferentes no mesmo mês")
def test_registrar_documentos_diferentes_no_mesmo_mes():
    pass


@_cenario("Separar gastos por pessoa")
def test_separar_gastos_por_pessoa():
    pass


@_cenario("Separar gastos por categoria")
def test_separar_gastos_por_categoria():
    pass


@_cenario("Não registrar documento com item pendente de confirmação")
def test_nao_registrar_documento_com_item_pendente():
    pass


@_cenario("Registrar gasto com mês presumido")
def test_registrar_gasto_com_mes_presumido():
    pass


@_cenario("Consultar o gasto mensal")
def test_consultar_gasto_mensal():
    pass


@_cenario("Consultar histórico de meses anteriores")
def test_consultar_historico_de_meses_anteriores():
    pass


@_cenario("Não misturar gastos de meses diferentes")
def test_nao_misturar_gastos_de_meses_diferentes():
    pass


@_cenario("Rejeitar mês de referência inválido")
def test_rejeitar_mes_de_referencia_invalido():
    pass


@_cenario("Rejeitar identificador anônimo inválido")
def test_rejeitar_identificador_anonimo_invalido():
    pass


@_cenario("Não utilizar ponto flutuante nos cálculos")
def test_nao_utilizar_ponto_flutuante():
    pass


# --- repositório em memória ---------------------------------------------------------


class RepositorioEmMemoria:
    def __init__(self) -> None:
        self.gastos: dict[str, Gasto] = {}

    def registrar(self, gasto: Gasto) -> bool:
        if self.gastos.get(gasto.documento_id) == gasto:
            return False
        self.gastos[gasto.documento_id] = gasto
        return True

    def buscar_por_documento(self, documento_id: str) -> Gasto | None:
        return self.gastos.get(documento_id)

    def listar_por_pessoa_e_periodo(
        self,
        identificador_anonimo: str,
        mes_inicial: MesDeReferencia,
        mes_final: MesDeReferencia,
    ) -> tuple[Gasto, ...]:
        return tuple(
            sorted(
                (
                    gasto
                    for gasto in self.gastos.values()
                    if gasto.identificador_anonimo == identificador_anonimo
                    and mes_inicial.valor <= gasto.mes.valor <= mes_final.valor
                ),
                key=lambda gasto: (gasto.mes.valor, gasto.documento_id),
            )
        )


@pytest.fixture
def contexto():
    return {
        "repositorio": RepositorioEmMemoria(),
        "pessoa": PESSOA,
        "mes": MES,
    }


def _evento(
    documento_id: str,
    pessoa: str = PESSOA,
    mes: str = MES,
    categoria: str = "mercado",
    total_centavos: int = 3606,
    mes_presumido: bool = False,
) -> ExtracaoRevisada:
    return ExtracaoRevisada(
        documento_id=documento_id,
        identificador=pessoa,
        categoria=categoria,
        mes=mes,
        mes_presumido=mes_presumido,
        total_centavos=total_centavos,
        revisada_pela_pessoa=True,
        alimentos=(),
    )


def _registrar_evento(contexto, evento: ExtracaoRevisada) -> None:
    criar_assinante_de_gastos(contexto["repositorio"])(evento)


def _consultar(contexto, pessoa: str | None = None, mes: str | None = None):
    return ConsultarGastoDoMes(contexto["repositorio"]).executar(
        identificador_anonimo=pessoa or contexto["pessoa"],
        mes=MesDeReferencia(mes or contexto["mes"]),
    )


# --- dado ----------------------------------------------------------------------------


@given("que existe um documento revisado sem pendências de confirmação")
def documento_revisado_sem_pendencias(contexto):
    contexto["evento"] = _evento("documento-1")


@given("que o documento possui identificador, pessoa, mês, categoria e valor pago")
def documento_com_dados(contexto):
    evento = contexto["evento"]
    assert evento.identificador == PESSOA
    assert evento.mes == MES
    assert evento.categoria == "mercado"
    assert evento.total_centavos == 3606


@given("que existe um documento cujo gasto já foi registrado")
def documento_ja_registrado(contexto):
    contexto["evento"] = _evento("documento-1")
    _registrar_evento(contexto, contexto["evento"])
    contexto["total_antes"] = 3606
    contexto["quantidade_antes"] = 1


@given("que existem dois documentos revisados diferentes da mesma pessoa")
def dois_documentos_da_mesma_pessoa(contexto):
    contexto["eventos"] = [
        _evento("documento-1", total_centavos=3606),
        _evento("documento-2", total_centavos=1500),
    ]


@given("que ambos pertencem ao mesmo mês e à mesma categoria")
def ambos_no_mesmo_mes_e_categoria(contexto):
    assert {e.mes for e in contexto["eventos"]} == {MES}
    assert {e.categoria for e in contexto["eventos"]} == {"mercado"}


@given("que duas pessoas possuem documentos revisados no mesmo mês")
def duas_pessoas_no_mesmo_mes(contexto):
    contexto["eventos"] = [
        _evento("documento-1", pessoa=PESSOA, total_centavos=3606),
        _evento("documento-2", pessoa=OUTRA_PESSOA, total_centavos=1500),
    ]


@given("que uma pessoa possui documentos revisados de categorias diferentes")
def documentos_de_categorias_diferentes(contexto):
    contexto["eventos"] = [
        _evento("documento-1", categoria="mercado", total_centavos=3606),
        _evento("documento-2", categoria="farmacia", total_centavos=1500),
    ]


@given("que um documento possui pelo menos um item pendente de confirmação")
def documento_com_item_pendente(contexto):
    contexto["nota"] = NotaLida(
        itens=[
            ItemDaNota(
                "TOMATE",
                valor_total_centavos=546,
                situacao=SituacaoDoItem.A_CONFIRMAR,
            )
        ],
        total_centavos=546,
    )


@given("que um documento revisado não possui data de emissão identificada")
def documento_sem_data_de_emissao(contexto):
    contexto["evento"] = _evento(
        "documento-1", mes=MES, mes_presumido=True, total_centavos=3606
    )


@given("que o mês do envio foi informado como referência")
def mes_do_envio_como_referencia(contexto):
    assert contexto["evento"].mes == MES
    assert contexto["evento"].mes_presumido is True


@given("que uma pessoa possui gastos registrados em um determinado mês")
def gastos_registrados_no_mes(contexto):
    _registrar_evento(contexto, _evento("documento-1", total_centavos=3606))
    _registrar_evento(
        contexto,
        _evento("documento-2", categoria="farmacia", total_centavos=1500),
    )
    contexto["evento_presumido"] = _evento(
        "documento-3", total_centavos=100, mes_presumido=True
    )
    _registrar_evento(contexto, contexto["evento_presumido"])


@given("que uma pessoa possui gastos registrados em meses diferentes")
def gastos_em_meses_diferentes(contexto):
    _registrar_evento(
        contexto, _evento("documento-1", mes=MES_ANTERIOR, total_centavos=2000)
    )
    _registrar_evento(contexto, _evento("documento-2", mes=MES, total_centavos=3606))


@given("que uma pessoa possui gastos em meses diferentes")
def gastos_em_meses_diferentes_para_consulta(contexto):
    gastos_em_meses_diferentes(contexto)


@given("que a consulta recebe um mês fora do formato AAAA-MM")
def consulta_com_mes_invalido(contexto):
    contexto["mes_invalido"] = "12-2026"


@given("que a consulta recebe um identificador que não é um UUID v4 válido")
def consulta_com_identificador_invalido(contexto):
    contexto["identificador_invalido"] = "identificador-invalido"


@given("que existem gastos com valores em centavos")
def gastos_com_valores_em_centavos(contexto):
    _registrar_evento(contexto, _evento("documento-1", total_centavos=3606))
    _registrar_evento(contexto, _evento("documento-2", total_centavos=1500))


# --- quando --------------------------------------------------------------------------


@when("o Cifrão registrar o gasto do documento")
def cifrao_registra_gasto_do_documento(contexto):
    _registrar_evento(contexto, contexto["evento"])


@when("o Cifrão receber novamente o mesmo documento")
def cifrao_recebe_documento_novamente(contexto):
    gasto = Gasto(
        documento_id=contexto["evento"].documento_id,
        identificador_anonimo=contexto["evento"].identificador,
        mes=MesDeReferencia(contexto["evento"].mes),
        categoria=CategoriaDeGasto(contexto["evento"].categoria),
        valor=Dinheiro(contexto["evento"].total_centavos),
        mes_presumido=contexto["evento"].mes_presumido,
    )
    contexto["registrado_de_novo"] = RegistrarGasto(contexto["repositorio"]).executar(
        gasto
    )


@when("o Cifrão registrar os dois gastos")
def cifrao_registra_dois_gastos(contexto):
    for evento in contexto["eventos"]:
        _registrar_evento(contexto, evento)


@when("o Cifrão registrar os gastos")
def cifrao_registra_gastos(contexto):
    cifrao_registra_dois_gastos(contexto)


@when("o Cifrão registrar o gasto")
def cifrao_registra_gasto(contexto):
    cifrao_registra_gasto_do_documento(contexto)


@when("o fluxo de revisão for concluído sem resolver essa pendência")
def fluxo_de_revisao_sem_resolver_pendencia(contexto):
    caso = LerNotaFiscal(leitor=None, fallback=None, estruturador=None, receitas=None)
    resultado = caso.responder(
        contexto["nota"],
        "Quanto gastei?",
        identificador=PESSOA,
        documento_id="documento-1",
    )
    contexto["resultado"] = resultado
    if resultado.evento is not None:
        _registrar_evento(contexto, resultado.evento)


@when("consultar o gasto desse mês")
def consultar_gasto_do_mes(contexto):
    contexto["consulta"] = _consultar(contexto)


@when("consultar o gasto de um mês")
def consultar_gasto_de_um_mes(contexto):
    contexto["consulta"] = _consultar(contexto)


@when("consultar um mês específico")
def consultar_mes_especifico(contexto):
    contexto["consulta"] = _consultar(contexto)


@when("o Cifrão consultar o gasto mensal")
def cifrao_consulta_gasto_mensal(contexto):
    if "eventos" in contexto:
        cifrao_registra_dois_gastos(contexto)
    contexto["consulta"] = _consultar(contexto)


@when("o Cifrão validar a consulta")
def cifrao_valida_consulta(contexto):
    if "mes_invalido" in contexto:
        with pytest.raises(ValueError):
            MesDeReferencia(contexto["mes_invalido"])
        contexto["rejeitado"] = True
    else:
        contexto["rejeitado"] = (
            IdentificadorAnonimo.ler(contexto["identificador_invalido"]) is None
        )


@when("o Cifrão validar a identificação da pessoa")
def cifrao_valida_identificacao(contexto):
    contexto["rejeitado"] = (
        IdentificadorAnonimo.ler(contexto["identificador_invalido"]) is None
    )


@when("o Cifrão calcular o total mensal")
def cifrao_calcula_total_mensal(contexto):
    contexto["consulta"] = _consultar(contexto)


# --- então ---------------------------------------------------------------------------


@then("deve existir um registro financeiro associado ao documento")
def existe_registro_para_documento(contexto):
    gasto = contexto["repositorio"].buscar_por_documento("documento-1")
    assert gasto is not None
    assert gasto.documento_id == "documento-1"


@then("o valor deve ser armazenado em centavos inteiros")
def valor_em_centavos_inteiros(contexto):
    gasto = contexto["repositorio"].buscar_por_documento("documento-1")
    assert isinstance(gasto.valor.centavos, int)
    assert gasto.valor.centavos == 3606


@then("o registro deve preservar o mês e a categoria informados")
def registro_preserva_mes_e_categoria(contexto):
    gasto = contexto["repositorio"].buscar_por_documento("documento-1")
    assert gasto.mes.valor == MES
    assert gasto.categoria.value == "mercado"


@then("o registro existente deve ser preservado")
def registro_existente_preservado(contexto):
    assert contexto["registrado_de_novo"] is False
    gasto = contexto["repositorio"].buscar_por_documento("documento-1")
    assert gasto is not None
    assert gasto.valor.centavos == 3606


@then("o total gasto não deve ser alterado")
def total_nao_alterado(contexto):
    consulta = _consultar(contexto)
    assert consulta.mes_atual.total.centavos == contexto["total_antes"]


@then("a quantidade de documentos não deve aumentar")
def quantidade_de_documentos_nao_aumenta(contexto):
    consulta = _consultar(contexto)
    assert consulta.mes_atual.quantidade_documentos == contexto["quantidade_antes"]


@then("devem existir dois registros financeiros")
def existem_dois_registros(contexto):
    assert len(contexto["repositorio"].gastos) == 2


@then("o total mensal deve corresponder à soma dos dois valores")
def total_e_soma_dos_dois_valores(contexto):
    consulta = _consultar(contexto)
    assert consulta.mes_atual.total.centavos == 3606 + 1500


@then("cada pessoa deve consultar somente os próprios gastos")
def cada_pessoa_consulta_so_os_proprios(contexto):
    consulta_pessoa = _consultar(contexto, pessoa=PESSOA)
    consulta_outra = _consultar(contexto, pessoa=OUTRA_PESSOA)
    assert consulta_pessoa.mes_atual.total.centavos == 3606
    assert consulta_outra.mes_atual.total.centavos == 1500


@then("os valores de uma pessoa não devem compor o total da outra")
def valores_nao_se_misturam(contexto):
    consulta_pessoa = _consultar(contexto, pessoa=PESSOA)
    assert consulta_pessoa.mes_atual.quantidade_documentos == 1


@then("deve apresentar o valor de cada categoria separadamente")
def valor_de_cada_categoria(contexto):
    por_categoria = contexto["consulta"].mes_atual.por_categoria
    assert por_categoria[CategoriaDeGasto.MERCADO].centavos == 3606
    assert por_categoria[CategoriaDeGasto.FARMACIA].centavos == 1500


@then("o total deve corresponder à soma das categorias")
def total_e_soma_das_categorias(contexto):
    consulta = contexto["consulta"]
    soma_categorias = sum(
        valor.centavos for valor in consulta.mes_atual.por_categoria.values()
    )
    assert consulta.mes_atual.total.centavos == soma_categorias == 3606 + 1500


@then("o documento não deve gerar registro financeiro")
def documento_nao_gera_registro(contexto):
    assert contexto["resultado"].status == "revisao_pendente"
    assert contexto["resultado"].evento is None
    assert contexto["repositorio"].gastos == {}


@then("deve utilizar o mês do envio")
def utiliza_mes_do_envio(contexto):
    gasto = contexto["repositorio"].buscar_por_documento("documento-1")
    assert gasto.mes.valor == MES


@then("deve marcar o registro como mês presumido")
def marca_registro_como_mes_presumido(contexto):
    gasto = contexto["repositorio"].buscar_por_documento("documento-1")
    assert gasto.mes_presumido is True


@then("deve receber o total em centavos")
def recebe_total_em_centavos(contexto):
    assert contexto["consulta"].mes_atual.total.centavos == 3606 + 1500 + 100


@then("os valores por categoria")
def recebe_valores_por_categoria(contexto):
    por_categoria = contexto["consulta"].mes_atual.por_categoria
    assert por_categoria[CategoriaDeGasto.MERCADO].centavos == 3606 + 100
    assert por_categoria[CategoriaDeGasto.FARMACIA].centavos == 1500


@then("a quantidade de documentos registrados")
def recebe_quantidade_de_documentos(contexto):
    assert contexto["consulta"].mes_atual.quantidade_documentos == 3


@then("a quantidade de documentos com mês presumido")
def recebe_quantidade_com_mes_presumido(contexto):
    assert contexto["consulta"].mes_atual.quantidade_meses_presumidos == 1


@then("deve receber os valores históricos dos meses anteriores disponíveis")
def recebe_historico(contexto):
    meses = [mes.mes.valor for mes in contexto["consulta"].historico]
    assert MES_ANTERIOR in meses


@then("cada mês deve apresentar seus totais e valores por categoria")
def cada_mes_com_totais_e_categorias(contexto):
    historico = {mes.mes.valor: mes for mes in contexto["consulta"].historico}
    assert historico[MES_ANTERIOR].total.centavos == 2000
    assert (
        historico[MES_ANTERIOR].por_categoria[CategoriaDeGasto.MERCADO].centavos == 2000
    )


@then("os dados devem pertencer somente à pessoa consultada")
def dados_so_da_pessoa_consultada(contexto):
    consulta_outra = _consultar(contexto, pessoa=OUTRA_PESSOA)
    assert consulta_outra.mes_atual.total.centavos == 0
    assert consulta_outra.historico == ()


@then("o total mensal deve considerar somente os documentos daquele mês")
def total_so_do_mes_consultado(contexto):
    assert contexto["consulta"].mes_atual.total.centavos == 3606


@then("os meses anteriores devem aparecer separadamente no histórico")
def meses_anteriores_separados_no_historico(contexto):
    historico = {mes.mes.valor: mes for mes in contexto["consulta"].historico}
    assert historico[MES_ANTERIOR].total.centavos == 2000
    assert historico[MES_ANTERIOR].quantidade_documentos == 1


@then("deve rejeitar o mês inválido")
def rejeita_mes_invalido(contexto):
    assert contexto["rejeitado"] is True


@then("deve rejeitar a consulta")
def rejeita_consulta(contexto):
    assert contexto["rejeitado"] is True


@then("a soma deve utilizar inteiros")
def soma_utiliza_inteiros(contexto):
    total = contexto["consulta"].mes_atual.total
    assert isinstance(total.centavos, int)
    assert type(total.centavos) is int


@then("o resultado deve corresponder exatamente à soma dos valores registrados")
def resultado_e_soma_exata(contexto):
    assert contexto["consulta"].mes_atual.total.centavos == 3606 + 1500
