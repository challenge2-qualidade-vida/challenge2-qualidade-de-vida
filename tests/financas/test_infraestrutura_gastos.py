from uuid import UUID

import pytest

from economia.financas.dominio.gastos import Gasto
from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)
from economia.financas.infraestrutura.repositorio_gastos_postgres import (
    RepositorioDeGastosPostgres,
)

IDENTIFICADOR = "123e4567-e89b-42d3-a456-426614174000"


def criar_gasto() -> Gasto:
    return Gasto(
        documento_id="documento-1",
        identificador_anonimo=IDENTIFICADOR,
        mes=MesDeReferencia("2026-12"),
        categoria=CategoriaDeGasto.MERCADO,
        valor=Dinheiro(7250),
        mes_presumido=True,
    )


def criar_linha(
    documento_id: str = "documento-1",
    mes: str = "2026-12",
    categoria: str = "mercado",
    valor_centavos: int = 7250,
    mes_presumido: bool = True,
) -> dict:
    return {
        "documento_id": documento_id,
        "identificador_anonimo": UUID(IDENTIFICADOR),
        "ano_mes": mes,
        "categoria": categoria,
        "valor_centavos": valor_centavos,
        "mes_presumido": mes_presumido,
        "registrado_em": None,
    }


class _ResultadoRegistro:
    """Resultado de um INSERT ... RETURNING: devolve o id quando houve
    inserção ou atualização, ou nada quando o gasto já era idêntico."""

    def __init__(self, inserido: bool) -> None:
        self._inserido = inserido

    def scalar_one_or_none(self):
        return "documento-1" if self._inserido else None


class EngineFalso:
    def __init__(self, resultado=None, registro_inserido=True):
        self.comandos = []
        self.resultado = resultado
        self.registro_inserido = registro_inserido

    def begin(self):
        engine = self

        class Conexao:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, comando):
                engine.comandos.append(comando)
                if engine.resultado is not None:
                    return engine.resultado
                return _ResultadoRegistro(engine.registro_inserido)

        return Conexao()


class ResultadoBusca:
    def __init__(self, linhas):
        self.linhas = linhas

    def mappings(self):
        return self

    def first(self):
        return self.linhas[0] if self.linhas else None

    def all(self):
        return self.linhas


def test_registrar_insere_um_gasto_por_documento():
    engine = EngineFalso()
    repositorio = RepositorioDeGastosPostgres(engine)

    repositorio.registrar(criar_gasto())

    assert len(engine.comandos) == 1
    sql = str(engine.comandos[0].compile(dialect=_postgres()))
    assert "INSERT INTO gasto" in sql
    assert "ON CONFLICT (documento_id) DO UPDATE SET" in sql


def test_registrar_retorna_true_quando_insere():
    repositorio = RepositorioDeGastosPostgres(EngineFalso())

    assert repositorio.registrar(criar_gasto()) is True


def test_registrar_retorna_false_quando_documento_ja_existe():
    repositorio = RepositorioDeGastosPostgres(EngineFalso(registro_inserido=False))

    assert repositorio.registrar(criar_gasto()) is False


def test_registrar_atualiza_gasto_quando_valor_muda():
    engine = EngineFalso()
    repositorio = RepositorioDeGastosPostgres(engine)

    assert repositorio.registrar(criar_gasto()) is True

    sql = str(engine.comandos[0].compile(dialect=_postgres()))
    assert "ON CONFLICT (documento_id) DO UPDATE SET" in sql
    assert "valor_centavos = excluded.valor_centavos" in sql
    assert "categoria = excluded.categoria" in sql
    assert "ano_mes = excluded.ano_mes" in sql
    assert "mes_presumido = excluded.mes_presumido" in sql
    assert "IS DISTINCT FROM" in sql


def test_registrar_atualiza_somente_quando_algum_campo_muda():
    engine = EngineFalso(registro_inserido=False)
    repositorio = RepositorioDeGastosPostgres(engine)

    # O RETURNING não devolve linha quando o gasto já era idêntico.
    assert repositorio.registrar(criar_gasto()) is False


def test_registrar_devolve_documento_id_no_returning():
    engine = EngineFalso()
    repositorio = RepositorioDeGastosPostgres(engine)

    repositorio.registrar(criar_gasto())

    sql = str(engine.comandos[0].compile(dialect=_postgres()))
    assert "RETURNING gasto.documento_id" in sql


def test_registrar_preserva_os_dados_do_gasto():
    engine = EngineFalso()
    repositorio = RepositorioDeGastosPostgres(engine)

    repositorio.registrar(criar_gasto())

    comando = engine.comandos[0]
    valores = comando.compile(dialect=_postgres()).params

    assert valores["documento_id"] == "documento-1"
    assert valores["identificador_anonimo"] == UUID(IDENTIFICADOR)
    assert valores["ano_mes"] == "2026-12"
    assert valores["categoria"] == "mercado"
    assert valores["valor_centavos"] == 7250
    assert valores["mes_presumido"] is True


def test_registrar_aceita_identificador_anonimo_uuid():
    engine = EngineFalso()
    repositorio = RepositorioDeGastosPostgres(engine)

    repositorio.registrar(criar_gasto())

    assert len(engine.comandos) == 1


def test_buscar_por_documento_retorna_gasto():
    engine = EngineFalso(resultado=ResultadoBusca([criar_linha()]))
    repositorio = RepositorioDeGastosPostgres(engine)

    resultado = repositorio.buscar_por_documento("documento-1")

    assert resultado == criar_gasto()


def test_buscar_por_documento_retorna_none_quando_nao_encontra():
    repositorio = RepositorioDeGastosPostgres(EngineFalso(resultado=ResultadoBusca([])))

    assert repositorio.buscar_por_documento("inexistente") is None


def test_listar_por_pessoa_e_periodo_retorna_gastos():
    linhas = [
        criar_linha(),
        criar_linha(
            documento_id="documento-2",
            mes="2026-11",
            categoria="farmacia",
            valor_centavos=3500,
            mes_presumido=False,
        ),
    ]
    engine = EngineFalso(resultado=ResultadoBusca(linhas))
    repositorio = RepositorioDeGastosPostgres(engine)

    resultado = repositorio.listar_por_pessoa_e_periodo(
        IDENTIFICADOR,
        MesDeReferencia("2026-11"),
        MesDeReferencia("2026-12"),
    )

    assert len(resultado) == 2
    assert resultado[0].documento_id == "documento-1"
    assert resultado[1].documento_id == "documento-2"
    assert resultado[1].categoria == CategoriaDeGasto.FARMACIA


def test_listar_por_pessoa_e_periodo_filtra_pela_pessoa():
    engine = EngineFalso(resultado=ResultadoBusca([]))
    repositorio = RepositorioDeGastosPostgres(engine)

    repositorio.listar_por_pessoa_e_periodo(
        IDENTIFICADOR,
        MesDeReferencia("2026-11"),
        MesDeReferencia("2026-12"),
    )

    comando = engine.comandos[0]
    compilado = comando.compile(dialect=_postgres())
    sql = str(compilado)

    assert "identificador_anonimo" in sql
    assert UUID(IDENTIFICADOR) in compilado.params.values()


def test_listar_por_pessoa_e_periodo_usa_limites_inclusivos():
    engine = EngineFalso(resultado=ResultadoBusca([]))
    repositorio = RepositorioDeGastosPostgres(engine)

    repositorio.listar_por_pessoa_e_periodo(
        IDENTIFICADOR,
        MesDeReferencia("2026-11"),
        MesDeReferencia("2026-12"),
    )

    compilado = engine.comandos[0].compile(dialect=_postgres())
    sql = str(compilado)

    assert "gasto.ano_mes >=" in sql
    assert "gasto.ano_mes <=" in sql
    assert "2026-11" in compilado.params.values()
    assert "2026-12" in compilado.params.values()


def test_listar_por_pessoa_e_periodo_retorna_tupla_vazia():
    repositorio = RepositorioDeGastosPostgres(EngineFalso(resultado=ResultadoBusca([])))

    resultado = repositorio.listar_por_pessoa_e_periodo(
        IDENTIFICADOR,
        MesDeReferencia("2026-11"),
        MesDeReferencia("2026-12"),
    )

    assert resultado == ()


def test_listar_por_pessoa_e_periodo_rejeita_intervalo_invertido():
    engine = EngineFalso()
    repositorio = RepositorioDeGastosPostgres(engine)

    with pytest.raises(ValueError):
        repositorio.listar_por_pessoa_e_periodo(
            IDENTIFICADOR,
            MesDeReferencia("2027-01"),
            MesDeReferencia("2026-12"),
        )

    assert engine.comandos == []


def test_repositorio_criado_pela_url():
    repositorio = RepositorioDeGastosPostgres.criar(
        "postgresql+psycopg://u@localhost/db"
    )

    assert repositorio._engine.url.database == "db"


def test_repositorio_rejeita_identificador_anonimo_invalido():
    gasto_invalido = Gasto(
        documento_id="documento-1",
        identificador_anonimo="invalido",
        mes=MesDeReferencia("2026-12"),
        categoria=CategoriaDeGasto.MERCADO,
        valor=Dinheiro(100),
    )
    repositorio = RepositorioDeGastosPostgres(EngineFalso())

    with pytest.raises(ValueError):
        repositorio.registrar(gasto_invalido)


def test_listar_por_pessoa_e_periodo_rejeita_uuid_invalido():
    repositorio = RepositorioDeGastosPostgres(EngineFalso())

    with pytest.raises(ValueError):
        repositorio.listar_por_pessoa_e_periodo(
            "invalido",
            MesDeReferencia("2026-11"),
            MesDeReferencia("2026-12"),
        )


def _postgres():
    from sqlalchemy.dialects import postgresql

    return postgresql.dialect()
