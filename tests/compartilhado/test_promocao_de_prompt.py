"""Promoção controlada de prompt (E2, spec 180), com o Langfuse e a avaliação falsos."""

import pytest

from economia.compartilhado.infraestrutura.contratos_dos_prompts import (
    trechos_que_faltam,
)
from economia.compartilhado.infraestrutura.prompts_langfuse import PromptsDoLangfuse
from economia.compartilhado.infraestrutura.rotulos_langfuse import RotulosDoLangfuse
from economia.compartilhado.promocao_de_prompt import (
    PromocaoRecusada,
    PromoverPrompt,
    VersaoDoPrompt,
    com_rotulo,
    conjunto_da_avaliacao,
    sem_rotulo,
    versao_para_voltar,
)

NOME = "miau-ricio/extrair_ingredientes"
BOM = "Devolva ingredientes_pt e ingredientes_en"


class RotulosFalsos:
    """Versões de um prompt com rótulos únicos entre as versões, como no Langfuse."""

    def __init__(self, textos, producao):
        self.textos = textos
        self.rotulos = {v: [] for v in textos}
        self.rotulos[producao] = ["production"]
        self.historico = []

    def por_versao(self, nome, versao):
        return VersaoDoPrompt(versao, self.textos[versao], tuple(self.rotulos[versao]))

    def por_rotulo(self, nome, rotulo):
        [versao] = [v for v, r in self.rotulos.items() if rotulo in r]
        return self.por_versao(nome, versao)

    def definir_rotulos(self, nome, versao, rotulos):
        for outra in self.rotulos:
            if outra != versao:
                self.rotulos[outra] = [
                    r for r in self.rotulos[outra] if r not in rotulos
                ]
        self.rotulos[versao] = list(rotulos)
        self.historico.append((versao, list(rotulos)))


def _caso(rotulos, aprovado=True, avaliacoes=None):
    registros = []

    def avaliar(nome, rotulo, conjunto):
        # durante a avaliação, a candidata tem o rótulo candidato e não o production
        assert rotulo in rotulos.rotulos[3]
        if avaliacoes is not None:
            avaliacoes.append((nome, rotulo, conjunto))
        if isinstance(aprovado, Exception):
            raise aprovado
        return aprovado

    caso = PromoverPrompt(
        rotulos, trechos_que_faltam, avaliar, registros.append, "pessoa-de-teste"
    )
    return caso, registros


def test_versao_aprovada_recebe_o_production_e_perde_o_candidato():
    rotulos = RotulosFalsos({2: BOM, 3: BOM}, producao=2)
    avaliacoes = []
    caso, registros = _caso(rotulos, avaliacoes=avaliacoes)

    promocao = caso.promover(NOME, 3)

    assert avaliacoes == [(NOME, "candidato", "receitas")]
    assert rotulos.rotulos == {2: [], 3: ["production"]}
    assert (promocao.de, promocao.para, promocao.resultado) == (2, 3, "aprovado")
    assert registros[0].quem == "pessoa-de-teste"


def test_versao_reprovada_nao_mexe_no_production():
    rotulos = RotulosFalsos({2: BOM, 3: BOM}, producao=2)
    caso, registros = _caso(rotulos, aprovado=False)

    assert caso.promover(NOME, 3).resultado == "reprovado"
    assert rotulos.rotulos == {2: ["production"], 3: []}
    assert registros[0].resultado == "reprovado"


def test_avaliacao_que_quebra_tira_o_candidato():
    rotulos = RotulosFalsos({2: BOM, 3: BOM}, producao=2)
    caso, registros = _caso(rotulos, aprovado=RuntimeError("Ollama fora"))

    with pytest.raises(RuntimeError):
        caso.promover(NOME, 3)
    assert rotulos.rotulos == {2: ["production"], 3: []}
    assert registros == []


def test_contrato_quebrado_recusa_antes_da_avaliacao():
    rotulos = RotulosFalsos({2: BOM, 3: "Devolva só ingredientes_pt"}, producao=2)
    caso, _ = _caso(rotulos)

    with pytest.raises(PromocaoRecusada, match="ingredientes_en"):
        caso.promover(NOME, 3)
    assert rotulos.historico == []


def test_prompt_sem_avaliacao_exige_a_opcao_explicita():
    # um prompt do juiz sem contrato registrado, para isolar a regra da avaliação
    nome = "juiz/exemplo"
    rotulos = RotulosFalsos({1: "versão 1", 2: "versão 2"}, 1)
    caso, _ = _caso(rotulos)

    with pytest.raises(PromocaoRecusada, match="--sem-avaliacao"):
        caso.promover(nome, 2)
    promocao = caso.promover(nome, 2, sem_avaliacao=True)
    assert promocao.detalhes == {"avaliacao": "dispensada"}
    assert rotulos.rotulos[2] == ["production"]


def test_promover_a_propria_production_e_recusado():
    caso, _ = _caso(RotulosFalsos({2: BOM}, producao=2))
    with pytest.raises(PromocaoRecusada, match="já é a production"):
        caso.promover(NOME, 2)


def test_voltar_usa_o_registro_da_ultima_promocao():
    rotulos = RotulosFalsos({2: BOM, 3: BOM, 5: BOM}, producao=5)
    caso, _ = _caso(rotulos)
    anteriores = [
        {"acao": "promover", "nome": NOME, "de": 2, "para": 5, "resultado": "aprovado"}
    ]

    promocao = caso.voltar(NOME, anteriores)

    assert (promocao.de, promocao.para, promocao.resultado) == (5, 2, "revertido")
    assert rotulos.rotulos[2] == ["production"]


def test_versao_para_voltar_sem_registro_e_a_anterior():
    assert versao_para_voltar([], NOME, 4) == 3
    with pytest.raises(PromocaoRecusada):
        versao_para_voltar([], NOME, 1)


def test_rotulos_sem_o_latest_e_sem_repetir():
    assert com_rotulo(["latest", "production", "v2"], "candidato") == [
        "production",
        "v2",
        "candidato",
    ]
    assert sem_rotulo(["latest", "candidato", "v2"], "candidato") == ["v2"]
    assert conjunto_da_avaliacao("verificacao/analise") == "verificacao"
    assert conjunto_da_avaliacao("recibaldo/estruturar_itens") is None


def test_rotulos_do_langfuse_codificam_a_pasta_do_prompt():
    chamadas = []

    class Versoes:
        def update(self, **dados):
            chamadas.append(dados)

    class Cliente:
        api = type("Api", (), {"prompt_version": Versoes()})()

    RotulosDoLangfuse(Cliente()).definir_rotulos(NOME, 3, ["production"])

    assert chamadas == [
        {
            "name": "miau-ricio%2Fextrair_ingredientes",
            "version": 3,
            "new_labels": ["production"],
        }
    ]


def test_prompt_sobreposto_le_o_rotulo_do_candidato(tmp_path):
    pedidos = []

    class Prompt:
        version = 3
        prompt = "texto do candidato"

    class Cliente:
        def get_prompt(self, nome, label, cache_ttl_seconds):
            pedidos.append((nome, label))
            return Prompt()

    prompts = PromptsDoLangfuse(Cliente(), tmp_path, sobrepostos={NOME: "candidato"})

    prompts.carregar("miau-ricio", "extrair_ingredientes")
    prompts.carregar("miau-ricio", "pedido_de_citacao")
    # um rótulo pedido de propósito (ex.: @v2) não é sobreposto
    prompts.carregar("miau-ricio", "extrair_ingredientes@v2")

    assert pedidos == [
        (NOME, "candidato"),
        ("miau-ricio/pedido_de_citacao", "production"),
        (NOME, "v2"),
    ]
