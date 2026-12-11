import json
from datetime import UTC, datetime

import pytest
from sqlalchemy.dialects import postgresql

from economia.conversa.aplicacao.avaliar_resposta import (
    AvaliarResposta,
    RespostaDesconhecida,
    RespostaEmitida,
    curar,
    emitir_resposta,
    normalizar,
)
from economia.conversa.aplicacao.consentimento import (
    GerirConsentimento,
    VersaoDoTermoDesatualizada,
)
from economia.conversa.dominio.avaliacao_da_pessoa import (
    AgenteAvaliado,
    AvaliacaoDaPessoa,
    MotivoDaAvaliacao,
)
from economia.conversa.dominio.consentimento import VERSAO_DO_TERMO, Consentimento
from economia.conversa.infraestrutura.repositorios_postgres import (
    RepositorioDeAvaliacoesPostgres,
    RepositorioDeConsentimentosPostgres,
)
from economia.conversa.infraestrutura.respostas_e_notas import (
    NotasDaPessoaLangfuse,
    RegistroDeRespostasRedis,
    eh_trace_do_langfuse,
)
from tests.conftest import RedisEmMemoria

PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"
TRACE = "9e1d4c2b7a6f45e8b3c1d0a9f8e7d6c5"
AGORA = datetime(2026, 12, 10, 12, tzinfo=UTC)


# --- domínio -----------------------------------------------------------------------------


def test_aceite_revogado_ou_de_outra_versao_nao_vale():
    aceite = Consentimento(PESSOA, VERSAO_DO_TERMO, AGORA)

    assert aceite.vale_para()
    assert not Consentimento(PESSOA, "2026-11-01", AGORA).vale_para()
    assert not Consentimento(PESSOA, VERSAO_DO_TERMO, AGORA, AGORA).vale_para()


def test_resposta_util_nao_tem_motivo():
    with pytest.raises(ValueError, match="útil não tem motivo"):
        AvaliacaoDaPessoa(
            TRACE, PESSOA, AgenteAvaliado.MIA, "p", True, MotivoDaAvaliacao.OUTRO
        )


def test_comentario_longo_e_recusado():
    with pytest.raises(ValueError, match="500"):
        AvaliacaoDaPessoa(
            TRACE, PESSOA, AgenteAvaliado.MIA, "p", False, comentario="x" * 501
        )


# --- consentimento -----------------------------------------------------------------------


class Consentimentos:
    def __init__(self):
        self.chamadas = []
        self.ultimo_aceite = None

    def aceitar(self, identificador, versao, momento):
        self.chamadas.append(("aceitar", versao))
        self.ultimo_aceite = Consentimento(identificador, versao, momento)

    def revogar(self, identificador, momento):
        self.chamadas.append(("revogar", momento))
        self.ultimo_aceite = Consentimento(
            identificador, self.ultimo_aceite.versao, AGORA, momento
        )

    def ultimo(self, identificador):
        return self.ultimo_aceite


def test_aceitar_versao_que_nao_e_a_atual_e_recusado():
    repositorio = Consentimentos()
    gerir = GerirConsentimento(repositorio, relogio=lambda: AGORA)

    with pytest.raises(VersaoDoTermoDesatualizada, match=VERSAO_DO_TERMO):
        gerir.aceitar(PESSOA, "2026-01-01")
    assert repositorio.chamadas == []


def test_aceitar_revogar_e_consultar():
    repositorio = Consentimentos()
    gerir = GerirConsentimento(repositorio, relogio=lambda: AGORA)

    assert not gerir.tem_consentimento(PESSOA)
    gerir.aceitar(PESSOA, VERSAO_DO_TERMO)
    assert gerir.consultar(PESSOA).versao_aceita == VERSAO_DO_TERMO
    gerir.revogar(PESSOA)

    situacao = gerir.consultar(PESSOA)
    assert (situacao.aceito, situacao.versao_aceita) == (False, None)


# --- avaliação da pessoa -----------------------------------------------------------------


class Avaliacoes:
    def __init__(self):
        self.gravadas = []

    def gravar(self, avaliacao):
        self.gravadas.append(avaliacao)

    def listar(self, desde):
        return self.gravadas


def _registro_com_resposta(pergunta="Tem receita com chuchu?"):
    registro = RegistroDeRespostasRedis(RedisEmMemoria())
    emitir_resposta(registro, TRACE, AgenteAvaliado.MIAU_RICIO, pergunta)
    return registro


def test_pergunta_emitida_e_guardada_mascarada():
    registro = _registro_com_resposta("Meu email é ana@exemplo.com, tem receita?")

    assert "ana@exemplo.com" not in registro.ler(TRACE).pergunta


def test_avaliar_resposta_que_nao_foi_emitida_da_erro():
    caso = AvaliarResposta(RegistroDeRespostasRedis(RedisEmMemoria()), Avaliacoes())

    with pytest.raises(RespostaDesconhecida):
        caso.executar(TRACE, PESSOA, True)


def test_falha_no_langfuse_nao_perde_a_avaliacao(caplog):
    class NotasQuebradas:
        def registrar(self, avaliacao):
            raise ConnectionError("Langfuse fora do ar")

    avaliacoes = Avaliacoes()
    caso = AvaliarResposta(_registro_com_resposta(), avaliacoes, NotasQuebradas())

    caso.executar(TRACE, PESSOA, False, "resposta_errada", "  ")

    [gravada] = avaliacoes.gravadas
    assert gravada.comentario is None
    assert "registro_langfuse_falhou" in [
        getattr(r, "evento", "") for r in caplog.records
    ]


def test_motivo_desconhecido_da_erro_de_valor():
    caso = AvaliarResposta(_registro_com_resposta(), Avaliacoes())

    with pytest.raises(ValueError):
        caso.executar(TRACE, PESSOA, False, "nao_gostei")


def test_normalizar_tira_acento_maiuscula_e_espacos():
    assert normalizar("  Pão  de   QUEIJO ") == "pao de queijo"


def test_curadoria_sem_comentario_agrupa_pela_pergunta():
    avaliacao = AvaliacaoDaPessoa(
        TRACE,
        PESSOA,
        AgenteAvaliado.MIAU_RICIO,
        "Tem receita com jiló?",
        False,
        MotivoDaAvaliacao.NAO_ENCONTROU_RECEITA,
    )

    resultado = curar([avaliacao])

    assert resultado.pedidos_de_receita == [
        {
            "pedido": "tem receita com jilo?",
            "quantidade": 1,
            "perguntas": ["Tem receita com jiló?"],
        }
    ]


# --- infraestrutura ----------------------------------------------------------------------


def test_registro_de_respostas_guarda_por_24_horas():
    redis = RedisEmMemoria()
    chamadas = []
    redis.set = lambda chave, valor, ex=None: chamadas.append(
        (chave, json.loads(valor), ex)
    )
    registro = RegistroDeRespostasRedis(redis)

    registro.emitir(TRACE, RespostaEmitida(AgenteAvaliado.MIA, "oi"))

    assert chamadas == [
        (f"economia:resposta:{TRACE}", {"agente": "mia", "pergunta": "oi"}, 86400)
    ]


def test_so_ids_de_trace_do_langfuse_recebem_score():
    scores = []
    cliente = type(
        "Cliente", (), {"create_score": lambda self, **d: scores.append(d)}
    )()
    notas = NotasDaPessoaLangfuse(cliente)
    avaliacao = AvaliacaoDaPessoa(
        "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c", PESSOA, AgenteAvaliado.MIA, "p", True
    )

    notas.registrar(avaliacao)

    assert scores == []
    assert eh_trace_do_langfuse(TRACE)
    assert not eh_trace_do_langfuse("nao-e-trace")


class Conexao:
    def __init__(self, engine):
        self._engine = engine

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, comando):
        self._engine.comandos.append(comando)
        return self

    def mappings(self):
        return self

    def first(self):
        return self._engine.linhas[0] if self._engine.linhas else None

    def all(self):
        return self._engine.linhas


class EngineFalso:
    def __init__(self, linhas=()):
        self.comandos = []
        self.linhas = list(linhas)

    def begin(self):
        return Conexao(self)

    def connect(self):
        return Conexao(self)


def _sql(comando) -> str:
    return str(comando.compile(dialect=postgresql.dialect()))


def test_aceite_e_upsert_por_pessoa_e_versao():
    engine = EngineFalso()

    RepositorioDeConsentimentosPostgres(engine).aceitar(PESSOA, VERSAO_DO_TERMO, AGORA)

    sql = _sql(engine.comandos[0])
    assert "INSERT INTO consentimento" in sql
    assert "ON CONFLICT (identificador_anonimo, versao_do_termo) DO UPDATE" in sql


def test_revogar_so_marca_os_aceites_validos():
    engine = EngineFalso()

    RepositorioDeConsentimentosPostgres(engine).revogar(PESSOA, AGORA)

    sql = _sql(engine.comandos[0])
    assert "UPDATE consentimento SET revogado_em" in sql
    assert "revogado_em IS NULL" in sql


def test_ultimo_aceite_vem_do_banco():
    linha = {
        "versao_do_termo": VERSAO_DO_TERMO,
        "aceito_em": AGORA,
        "revogado_em": None,
    }
    repositorio = RepositorioDeConsentimentosPostgres(EngineFalso([linha]))

    assert repositorio.ultimo(PESSOA) == Consentimento(PESSOA, VERSAO_DO_TERMO, AGORA)
    assert RepositorioDeConsentimentosPostgres(EngineFalso()).ultimo(PESSOA) is None


def test_avaliacao_e_upsert_e_listagem_volta_ao_dominio():
    engine = EngineFalso(
        [
            {
                "id_da_resposta": TRACE,
                "identificador_anonimo": PESSOA,
                "agente": "miau-ricio",
                "pergunta": "Tem receita?",
                "util": False,
                "motivo": "nao_encontrou_receita",
                "comentario": "torta",
            }
        ]
    )
    repositorio = RepositorioDeAvaliacoesPostgres(engine)

    repositorio.gravar(AvaliacaoDaPessoa(TRACE, PESSOA, AgenteAvaliado.MIA, "p", True))
    [lida] = repositorio.listar("2026-12-01")

    sql = _sql(engine.comandos[0])
    assert "ON CONFLICT (id_da_resposta, identificador_anonimo) DO UPDATE" in sql
    assert lida.motivo == MotivoDaAvaliacao.NAO_ENCONTROU_RECEITA
    assert lida.agente == AgenteAvaliado.MIAU_RICIO


def test_comando_curadoria_grava_os_dois_arquivos(tmp_path, monkeypatch, capsys):
    from economia.conversa.infraestrutura import repositorios_postgres
    from economia.receitas.cli import criar_parser

    avaliacao = AvaliacaoDaPessoa(
        TRACE,
        PESSOA,
        AgenteAvaliado.MIAU_RICIO,
        "Quanto dura o ovo?",
        False,
        MotivoDaAvaliacao.RESPOSTA_ERRADA,
    )
    monkeypatch.setattr(
        repositorios_postgres.RepositorioDeAvaliacoesPostgres,
        "criar",
        classmethod(lambda cls, url: _Fixas([avaliacao])),
    )

    args = criar_parser().parse_args(
        ["curadoria", "--desde", "2026-12-01", "--saida", str(tmp_path)]
    )
    args.funcao(args)

    candidatos = json.loads((tmp_path / "candidatos-regressao.json").read_text())
    assert [c["pergunta"] for c in candidatos] == ["Quanto dura o ovo?"]
    assert json.loads((tmp_path / "pedidos-de-receita.json").read_text()) == []
    assert "1 candidatos" in capsys.readouterr().out


class _Fixas:
    def __init__(self, avaliacoes):
        self._avaliacoes = avaliacoes

    def listar(self, desde):
        return self._avaliacoes


# --- fase 2c: o 👎 do Miau-ricio pede o retreino; a curadoria lê o juiz -----------------


class RetreinoFalso:
    def __init__(self, falhar=False):
        self.pedidos = []
        self._falhar = falhar

    def pedir(self, pergunta, comentario):
        if self._falhar:
            raise ConnectionError("Redis fora do ar")
        self.pedidos.append((pergunta, comentario))


@pytest.mark.parametrize(
    ("agente", "util", "pedidos"),
    [
        (AgenteAvaliado.MIAU_RICIO, False, [("Tem receita com chuchu?", "torta")]),
        (AgenteAvaliado.MIAU_RICIO, True, []),
        (AgenteAvaliado.VERIFICACAO, False, []),
        (AgenteAvaliado.MIA, False, []),
    ],
    ids=["miau-ricio-nao-util", "miau-ricio-util", "verificacao", "mia"],
)
def test_so_o_nao_util_do_miau_ricio_pede_o_retreino(agente, util, pedidos):
    registro = RegistroDeRespostasRedis(RedisEmMemoria())
    emitir_resposta(registro, TRACE, agente, "Tem receita com chuchu?")
    retreino = RetreinoFalso()
    caso = AvaliarResposta(registro, Avaliacoes(), retreino=retreino)

    caso.executar(
        TRACE, PESSOA, util, None if util else "outro", None if util else "torta"
    )

    assert retreino.pedidos == pedidos


def test_falha_ao_pedir_o_retreino_nao_perde_a_avaliacao(caplog):
    avaliacoes = Avaliacoes()
    caso = AvaliarResposta(
        _registro_com_resposta(), avaliacoes, retreino=RetreinoFalso(falhar=True)
    )

    caso.executar(TRACE, PESSOA, False, "nao_encontrou_receita", "torta de chuchu")

    assert len(avaliacoes.gravadas) == 1
    assert "retreino_nao_enfileirado" in [
        getattr(r, "evento", "") for r in caplog.records
    ]


def test_curadoria_junta_o_juiz_e_a_pessoa_na_mesma_pergunta():
    from economia.conversa.aplicacao.avaliar_resposta import (
        RespostaComNotaBaixa,
        curar,
    )

    avaliacao = AvaliacaoDaPessoa(
        TRACE,
        PESSOA,
        AgenteAvaliado.MIAU_RICIO,
        "Quanto dura o ovo?",
        False,
        MotivoDaAvaliacao.RESPOSTA_ERRADA,
    )
    resultado = curar(
        [avaliacao],
        [
            RespostaComNotaBaixa("t1", "Quanto dura o ovo?", 0.6),
            RespostaComNotaBaixa("t2", "Quanto dura o ovo?", 0.3),
            RespostaComNotaBaixa("t3", "Meu email é ana@exemplo.com", 0.2),
            RespostaComNotaBaixa("t4", "Como fazer arroz?", 0.7),
        ],
    )

    ovo, email = resultado.candidatos_regressao
    assert ovo["motivos"] == ["resposta_errada", "fidelidade_baixa"]
    assert ovo["nota"] == 0.3
    assert ovo["id_das_respostas"] == [TRACE, "t1", "t2"]
    assert "ana@exemplo.com" not in email["pergunta"]
    assert len(resultado.candidatos_regressao) == 2  # 0,7 não é abaixo do limiar


def test_comando_curadoria_le_as_notas_baixas_do_langfuse(
    tmp_path, monkeypatch, capsys
):
    from economia.compartilhado.infraestrutura import (
        notas_langfuse,
        observabilidade_langfuse,
    )
    from economia.conversa.infraestrutura import repositorios_postgres
    from economia.receitas.cli import criar_parser

    monkeypatch.setattr(
        repositorios_postgres.RepositorioDeAvaliacoesPostgres,
        "criar",
        classmethod(lambda cls, url: _Fixas([])),
    )
    monkeypatch.setattr(observabilidade_langfuse, "criar_cliente", lambda c: object())
    chamadas = []

    def baixas(cliente, avaliador, desde, limiar, observacao, chave, ambiente):
        chamadas.append((avaliador, desde.date().isoformat(), limiar, ambiente))
        return [{"trace_id": "t1", "nota": 0.4, "pergunta": "Como guardar alface?"}]

    monkeypatch.setattr(notas_langfuse, "respostas_com_nota_baixa", baixas)

    args = criar_parser().parse_args(
        ["curadoria", "--desde", "2026-12-01", "--saida", str(tmp_path)]
    )
    args.funcao(args)

    assert chamadas == [("fidelidade", "2026-12-01", 0.7, "producao")]
    [candidato] = json.loads((tmp_path / "candidatos-regressao.json").read_text())
    assert (candidato["pergunta"], candidato["nota"]) == ("Como guardar alface?", 0.4)


def test_comando_curadoria_sem_langfuse_nao_le_o_juiz(tmp_path, monkeypatch):
    from economia.compartilhado.infraestrutura import observabilidade_langfuse
    from economia.conversa.infraestrutura import repositorios_postgres
    from economia.receitas.cli import criar_parser

    monkeypatch.setattr(
        repositorios_postgres.RepositorioDeAvaliacoesPostgres,
        "criar",
        classmethod(lambda cls, url: _Fixas([])),
    )
    monkeypatch.setattr(observabilidade_langfuse, "criar_cliente", pytest.fail)

    args = criar_parser().parse_args(
        [
            "curadoria",
            "--desde",
            "2026-12-01",
            "--saida",
            str(tmp_path),
            "--sem-langfuse",
        ]
    )
    args.funcao(args)

    assert json.loads((tmp_path / "candidatos-regressao.json").read_text()) == []
