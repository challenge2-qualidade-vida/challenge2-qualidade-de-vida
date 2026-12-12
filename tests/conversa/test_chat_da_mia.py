"""Testes de unidade do chat da Mia: intenção, caso de uso, grafo e memória."""

import json

import pytest

from economia.conversa.aplicacao.conversar_com_mia import (
    AVISO_DE_REVISAO,
    AVISO_SEM_APROVACAO,
    AVISO_SEM_FONTE,
    TEXTO_DA_LEITURA_DEMORADA,
    TEXTO_DO_CIFRAO,
    TEXTO_RECIBO_SEM_ITENS,
    TEXTO_SEM_FONTE,
    TEXTO_SEM_RECIBO,
    ConversaInexistente,
    ConversarComMia,
    EstadoDaMia,
    conferir,
    texto_dos_itens,
)
from economia.conversa.dominio.intencao import (
    Intencao,
    alegacao_do_pedido,
    identificar_intencao,
    usa_o_ultimo_recibo,
)
from economia.conversa.infraestrutura.grafo_da_mia import GrafoDaMia
from economia.conversa.infraestrutura.memoria_redis import (
    PREFIXO,
    VALIDADE_S,
    MemoriaDaConversaRedis,
)
from tests.conversa.dubles import MemoriaEmDicionario, MiauRicio, Recibaldo, Verificador


@pytest.mark.parametrize(
    "texto, anexo, intencao",
    [
        ("", True, Intencao.LER_RECIBO),
        ("É verdade que ovo aumenta o colesterol?", True, Intencao.LER_RECIBO),
        ("É verdade que ovo aumenta o colesterol?", False, Intencao.VERIFICAR_ALEGACAO),
        ("Leite faz mal?", False, Intencao.VERIFICAR_ALEGACAO),
        ("feijão cura diabetes", False, Intencao.VERIFICAR_ALEGACAO),
        ("Verifique: café engorda", False, Intencao.VERIFICAR_ALEGACAO),
        ("Quanto gastei este mês?", False, Intencao.VER_GASTOS),
        ("Meu orçamento estourou?", False, Intencao.VER_GASTOS),
        ("Tenho um boleto para pagar", False, Intencao.VER_GASTOS),
        (
            "O que fazer com banana muito madura?",
            False,
            Intencao.RECEITAS_E_ALIMENTACAO,
        ),
        ("Que receita posso fazer com arroz?", False, Intencao.RECEITAS_E_ALIMENTACAO),
    ],
)
def test_identificar_intencao(texto, anexo, intencao):
    assert identificar_intencao(texto, anexo) is intencao


@pytest.mark.parametrize(
    "pedido, alegacao",
    [
        ("É verdade que ovo aumenta o colesterol?", "Ovo aumenta o colesterol"),
        ("Será que leite faz mal?", "Leite faz mal"),
        ("Verifique: café engorda", "Café engorda"),
        ("Mia, é verdade que feijão cura diabetes?", "Feijão cura diabetes"),
        ("Ovo aumenta o colesterol, é verdade?", "Ovo aumenta o colesterol"),
        ("Confirme se açúcar vicia", "Açúcar vicia"),
        ("É mito que manga com leite faz mal?", "Manga com leite faz mal"),
        ("Leite faz mal", "Leite faz mal"),
        ("?", "?"),
    ],
)
def test_alegacao_sem_o_pedido_em_volta(pedido, alegacao):
    assert alegacao_do_pedido(pedido) == alegacao


def test_usa_o_ultimo_recibo():
    assert usa_o_ultimo_recibo("Que receita posso fazer com o que comprei?")
    assert usa_o_ultimo_recibo("e com isso, o que cozinho?")
    assert not usa_o_ultimo_recibo("Que receita posso fazer com arroz?")


def _mia(**kwargs):
    agentes = {
        "memoria": MemoriaEmDicionario(),
        "miauricio": MiauRicio(),
        "verificador": Verificador(),
        "recibaldo": Recibaldo(),
    }
    agentes.update(kwargs)
    mia = ConversarComMia(**agentes, esperar=lambda s: None)
    return mia, agentes


def _eventos(mia, conversa, texto, anexo=None):
    return list(mia.responder(conversa, texto, anexo, None))


def test_pergunta_vai_ao_miauricio_e_texto_sai_por_paragrafo():
    mia, agentes = _mia()
    conversa = mia.criar_conversa()
    eventos = _eventos(mia, conversa, "O que fazer com banana muito madura?")
    assert [e.nome for e in eventos] == ["agente", "texto", "texto", "blocos", "fim"]
    assert eventos[0].dados == {
        "agente": "miauricio",
        "intencao": "receitas_e_alimentacao",
    }
    assert eventos[3].dados["receitas"]["encontrou"] is True
    assert agentes["miauricio"].perguntas == ["O que fazer com banana muito madura?"]


def test_conversa_inexistente():
    mia, _ = _mia()
    with pytest.raises(ConversaInexistente):
        list(mia.responder("nao-existe", "oi"))


def test_cifrao_ainda_nao_existe():
    mia, _ = _mia()
    eventos = _eventos(mia, mia.criar_conversa(), "Quanto gastei este mês?")
    assert eventos[0].dados["agente"] == "cifrao"
    assert eventos[1].dados == TEXTO_DO_CIFRAO.split("\n\n")[0]


def test_recibo_espera_a_leitura_e_guarda_o_documento():
    mia, agentes = _mia()
    conversa = mia.criar_conversa()
    eventos = _eventos(mia, conversa, "", anexo={"documento_id": "doc-1"})
    nomes = [e.nome for e in eventos]
    assert nomes[:2] == ["agente", "tarefa"] and nomes[-2:] == ["blocos", "fim"]
    assert agentes["recibaldo"].encaminhados[0][1] == "O que tem nesta nota?"
    assert agentes["recibaldo"].consultas == 2
    assert eventos[-2].dados["documento"]["status"] == "concluido"
    assert agentes["memoria"].dados[conversa]["ultimo_documento"] == "doc-1"


def test_leitura_demorada_avisa_para_acompanhar_na_tela_recibo():
    relogio = iter(range(0, 1000, 100))
    mia = ConversarComMia(
        MemoriaEmDicionario(),
        MiauRicio(),
        Verificador(),
        Recibaldo(consultas_ate_ler=99),
        espera_maxima_s=150,
        esperar=lambda s: None,
        relogio=lambda: next(relogio),
    )
    eventos = _eventos(mia, mia.criar_conversa(), "O que comprei?", anexo={})
    textos = [e.dados for e in eventos if e.nome == "texto"]
    assert textos == [TEXTO_DA_LEITURA_DEMORADA]


def test_receita_com_o_que_comprei_usa_o_ultimo_recibo():
    recibaldo = Recibaldo(alimentos=["tomate", "cebola"])
    mia, agentes = _mia(recibaldo=recibaldo)
    conversa = mia.criar_conversa()
    _eventos(mia, conversa, "Quanto deu?", anexo={})
    _eventos(mia, conversa, "Que receita posso fazer com o que comprei?")
    assert agentes["miauricio"].perguntas == [
        "Que receita posso fazer com tomate e cebola?"
    ]
    memoria = agentes["memoria"].dados[conversa]
    assert [m["quem"] for m in memoria["mensagens"]] == [
        "pessoa",
        "recibaldo",
        "pessoa",
        "miauricio",
    ]


def test_receita_do_recibo_tenta_outra_combinacao_quando_nao_encontra():
    recibaldo = Recibaldo(alimentos=["tomate", "cebola"])
    mia, agentes = _mia(recibaldo=recibaldo, miauricio=MiauRicio(encontra_na=2))
    conversa = mia.criar_conversa()
    _eventos(mia, conversa, "", anexo={})
    eventos = _eventos(mia, conversa, "e com isso, o que cozinho?")
    assert agentes["miauricio"].perguntas == [
        "Que receita posso fazer com tomate e cebola?",
        "Que receita posso fazer com tomate?",
    ]
    assert eventos[-2].dados["receitas"]["encontrou"] is True


def test_sem_recibo_na_conversa_a_pergunta_vai_como_esta():
    mia, agentes = _mia()
    _eventos(mia, mia.criar_conversa(), "Que receita posso fazer com o que comprei?")
    assert agentes["miauricio"].perguntas == [
        "Que receita posso fazer com o que comprei?"
    ]


def test_conferencia_da_mia():
    sem_fonte = EstadoDaMia(
        texto="x",
        intencao=Intencao.RECEITAS_E_ALIMENTACAO,
        resposta="inventado",
        receitas={"encontrou": True, "fontes": []},
    )
    assert conferir(sem_fonte).resposta == TEXTO_SEM_FONTE
    assert conferir(sem_fonte).aviso == AVISO_SEM_FONTE
    nao_encontrou = EstadoDaMia(
        texto="x",
        intencao=Intencao.RECEITAS_E_ALIMENTACAO,
        resposta="Não encontrei.",
        receitas={"encontrou": False, "fontes": []},
    )
    assert conferir(nao_encontrou) == nao_encontrou
    reprovado = EstadoDaMia(
        texto="x",
        intencao=Intencao.VERIFICAR_ALEGACAO,
        veredito={"veredito": {"aprovado_pela_validacao": False}},
    )
    assert conferir(reprovado).aviso == AVISO_SEM_APROVACAO
    pendente = EstadoDaMia(
        texto="x",
        intencao=Intencao.LER_RECIBO,
        documento={"status": "revisao_pendente"},
    )
    assert conferir(pendente).aviso == AVISO_DE_REVISAO


def test_memoria_guarda_so_as_ultimas_mensagens():
    mia, agentes = _mia()
    conversa = mia.criar_conversa()
    for _ in range(12):
        _eventos(mia, conversa, "Como guardar alface?")
    assert len(agentes["memoria"].dados[conversa]["mensagens"]) == 20


def test_grafo_do_langgraph_faz_o_mesmo_caminho():
    mia, agentes = _mia(orquestrador=GrafoDaMia())
    eventos = _eventos(mia, mia.criar_conversa(), "É verdade que leite faz mal?")
    assert eventos[0].dados["agente"] == "mia"
    assert agentes["verificador"].alegacoes == ["Leite faz mal"]
    assert eventos[-2].dados["veredito"]["veredito"]["classificacao"] == "parcial"


class RedisFalso:
    def __init__(self) -> None:
        self.valores, self.validades = {}, {}

    def get(self, chave):
        return self.valores.get(chave)

    def set(self, chave, valor, ex):
        self.valores[chave], self.validades[chave] = valor, ex


def test_memoria_no_redis_com_validade_de_24_horas():
    redis = RedisFalso()
    memoria = MemoriaDaConversaRedis(redis)
    conversa = memoria.criar()
    assert memoria.ler(conversa) == {"mensagens": [], "ultimo_documento": None}
    memoria.gravar(conversa, {"mensagens": [{"quem": "pessoa", "texto": "olá"}]})
    assert (
        json.loads(redis.valores[PREFIXO + conversa])["mensagens"][0]["texto"] == "olá"
    )
    assert redis.validades[PREFIXO + conversa] == VALIDADE_S == 86400
    assert memoria.ler("outra") is None


# --- itens do último recibo (spec 186) ----------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "quais sao os ingredientes que estavam na nota fiscal anexada?",
        "quais itens estavam na nota?",
        "o que tinha no recibo que enviei",
    ],
)
def test_pedir_os_itens_da_nota(texto):
    assert identificar_intencao(texto, False) is Intencao.VER_RECIBO


@pytest.mark.parametrize(
    "texto",
    [
        "o que consigo fazer de receita com os itens da nota fiscal anteriormente anexada",
        "me de receitas dos itens da nota anterior sem banana e sem manga",
    ],
)
def test_receita_com_a_nota_anexada_usa_o_recibo(texto):
    assert identificar_intencao(texto, False) is Intencao.RECEITAS_E_ALIMENTACAO
    assert usa_o_ultimo_recibo(texto)


def test_mia_lista_os_itens_do_ultimo_recibo_sem_llm():
    itens = [
        {"descricao": "BANANA CATURRA KG", "alimento": True},
        {"descricao": "AGUA SANTA CATARINA", "alimento": False},
    ]
    mia, agentes = _mia(recibaldo=Recibaldo(itens=itens))
    conversa = mia.criar_conversa()
    _eventos(mia, conversa, "", anexo={})
    eventos = _eventos(
        mia, conversa, "quais sao os ingredientes que estavam na nota fiscal anexada?"
    )
    assert eventos[0].dados == {"agente": "recibaldo", "intencao": "ver_recibo"}
    texto = next(e.dados for e in eventos if e.nome == "texto")
    assert "li 2 itens, 1 deles alimento" in texto
    assert "- 🍽️ BANANA CATURRA KG" in texto and "- AGUA SANTA CATARINA" in texto
    blocos = next(e.dados for e in eventos if e.nome == "blocos")
    assert blocos["documento"]["nota"]["itens"] == itens
    assert agentes["miauricio"].perguntas == []


def test_sem_recibo_na_conversa_a_mia_pede_a_foto():
    mia, _ = _mia()
    eventos = _eventos(mia, mia.criar_conversa(), "quais itens estavam na nota?")
    assert [e.dados for e in eventos if e.nome == "texto"] == [TEXTO_SEM_RECIBO]


def test_recibo_sem_itens_lidos():
    assert texto_dos_itens({"nota": {"itens": []}}) == TEXTO_RECIBO_SEM_ITENS
