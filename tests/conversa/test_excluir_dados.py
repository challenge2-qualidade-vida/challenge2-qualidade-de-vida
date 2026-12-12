"""Exclusão dos dados de uma pessoa (H1, spec 180)."""

import pytest

from economia.compartilhado.infraestrutura.exclusao_langfuse import (
    TracesDaPessoaLangfuse,
)
from economia.conversa.aplicacao.excluir_dados import (
    ExcluirDadosDaPessoa,
    IdentificadorInvalido,
)

PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"


class LugarFalso:
    def __init__(self, nome, quantos):
        self.nome = nome
        self.quantos = quantos
        self.apagados = []

    def contar(self, identificador):
        return self.quantos

    def apagar(self, identificador):
        self.apagados.append(identificador)
        return self.quantos


def test_sem_confirmar_so_conta():
    lugares = [LugarFalso("gastos", 3), LugarFalso("avaliações da pessoa", 2)]

    resultado = ExcluirDadosDaPessoa(lugares).executar(PESSOA)

    assert (resultado.apagado, resultado.total) == (False, 5)
    assert all(not lugar.apagados for lugar in lugares)


def test_confirmar_apaga_e_registra_sem_o_identificador(caplog):
    lugares = [LugarFalso("gastos", 3)]

    with caplog.at_level("INFO"):
        resultado = ExcluirDadosDaPessoa(lugares).executar(
            PESSOA.upper(), confirmar=True
        )

    assert resultado.registros == {"gastos": 3}
    assert lugares[0].apagados == [PESSOA]
    [registro] = [
        r
        for r in caplog.records
        if getattr(r, "evento", "") == "dados_da_pessoa_excluidos"
    ]
    assert PESSOA not in str(registro.__dict__)
    assert registro.registros == {"gastos": 3}


def test_identificador_que_nao_e_uuid_v4_e_recusado():
    lugar = LugarFalso("gastos", 1)
    with pytest.raises(IdentificadorInvalido):
        ExcluirDadosDaPessoa([lugar]).executar("pessoa@exemplo.test", confirmar=True)
    assert lugar.apagados == []


class Pagina:
    def __init__(self, dados, cursor=None):
        self.data = dados
        self.meta = type("Meta", (), {"cursor": cursor})()


class Observacao:
    def __init__(self, trace_id):
        self.trace_id = trace_id


def test_traces_da_pessoa_sao_apagados_em_lotes_sem_repetir():
    apagados = []
    filtros = []

    class Observacoes:
        def get_many(self, cursor=None, **dados):
            filtros.append(dados)
            if cursor is None:
                return Pagina([Observacao(f"t{n}") for n in range(150)], "2")
            return Pagina([Observacao("t0"), Observacao("t150")])

    class Traces:
        def delete_multiple(self, trace_ids):
            apagados.append(list(trace_ids))

    class Cliente:
        api = type("Api", (), {"observations": Observacoes(), "trace": Traces()})()

    lugar = TracesDaPessoaLangfuse(Cliente())

    assert lugar.apagar(PESSOA) == 151
    assert [len(lote) for lote in apagados] == [100, 51]
    assert filtros[0]["user_id"] == PESSOA


class Conexao:
    def __init__(self, registro, contagem=2):
        self._registro = registro
        self._contagem = contagem

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False

    def execute(self, comando):
        from sqlalchemy.dialects import postgresql

        self._registro.append(str(comando.compile(dialect=postgresql.dialect())))
        resultado = type("R", (), {})()
        resultado.rowcount = self._contagem
        resultado.scalar_one = lambda: self._contagem
        return resultado


class Engine:
    def __init__(self):
        self.comandos = []

    def connect(self):
        return Conexao(self.comandos)

    begin = connect


def test_postgres_da_conversa_apaga_historico_antes_da_conta():
    from economia.conversa.infraestrutura.exclusao_postgres import lugares_da_conversa

    engine = Engine()
    conta_e_historico, consentimento, avaliacoes, buscas = lugares_da_conversa(engine)
    assert buscas.nome == "buscas de receitas"

    assert conta_e_historico.apagar(PESSOA) == 4
    assert consentimento.apagar(PESSOA) == 2
    assert avaliacoes.contar(PESSOA) == 2
    apagar_historico, apagar_conta, apagar_consentimento, contar = engine.comandos
    assert apagar_historico.startswith("DELETE FROM historico_de_conversas")
    assert "conta.identificador_anonimo" in apagar_historico
    assert apagar_conta.startswith("DELETE FROM conta")
    assert apagar_consentimento.startswith("DELETE FROM consentimento")
    assert "FROM avaliacao_da_pessoa" in contar


def test_gastos_apaga_o_gasto_e_o_acumulado_antigo():
    from economia.financas.infraestrutura.repositorio_gastos_postgres import (
        GastosDaPessoaPostgres,
    )

    engine = Engine()
    assert GastosDaPessoaPostgres(engine).apagar(PESSOA) == 4
    assert [c.split(" WHERE")[0] for c in engine.comandos] == [
        "DELETE FROM gasto",
        "DELETE FROM gasto_do_mes",
    ]


def test_comando_mostra_o_que_seria_apagado(monkeypatch, capsys):
    from economia.conversa import cli

    monkeypatch.setattr(
        cli, "_lugares", lambda configuracao, sem_langfuse: [LugarFalso("gastos", 3)]
    )

    cli.main(["excluir-dados", "--identificador", PESSOA, "--sem-langfuse"])

    saida = capsys.readouterr().out
    assert "Seriam apagados: 3 registros." in saida
    assert "--confirmar" in saida
