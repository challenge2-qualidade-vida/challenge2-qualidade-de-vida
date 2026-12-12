"""Como a nota lida e a pergunta da pessoa viram a resposta (POC 8.6, RN32 a RN34).

O cruzamento das duas modalidades: a pergunta (texto) decide o que a pessoa quer, e a nota
(imagem) diz a categoria e quais alimentos estão disponíveis. A receita em si é escrita
pelo Miau-ricio, na camada de aplicação; aqui só se decide o caminho e o texto fixo.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from enum import StrEnum

from economia.leitura_documentos.dominio.nota_fiscal import (
    CategoriaDoEstabelecimento,
    ItemDaNota,
    NotaLida,
    SituacaoDoItem,
)

_PEDE_RECEITA = re.compile(
    r"receita|cozinh|prepar|fazer\s+(com|de|um|uma|o\s+que)|o\s+que\s+(eu\s+)?(posso\s+)?"
    r"(fazer|comer|cozinhar)|almoc|jantar|cafe\s+da\s+manha|lanche|prato",
    re.IGNORECASE,
)

NOMES_DA_CATEGORIA = {
    CategoriaDoEstabelecimento.MERCADO: "mercado",
    CategoriaDoEstabelecimento.FARMACIA: "farmácia",
    CategoriaDoEstabelecimento.OUTRO: "outro tipo de estabelecimento",
}


class TipoDeResposta(StrEnum):
    FOTO_ILEGIVEL = "foto_ilegivel"
    RECEITA = "receita"
    CONFIRMAR_ALIMENTOS = "confirmar_alimentos"
    SEM_ALIMENTOS = "sem_alimentos"
    RESUMO = "resumo"


@dataclass
class Decisao:
    tipo: TipoDeResposta
    mensagem: str
    alimentos: list[str] = field(default_factory=list)


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def pede_receita(pergunta: str) -> bool:
    return bool(_PEDE_RECEITA.search(_sem_acento(pergunta)))


def _nomes(itens: list[ItemDaNota]) -> list[str]:
    return [i.descricao for i in itens]


def reais(centavos: int) -> str:
    """R$ 1.234,56 só com inteiros: dinheiro nunca passa por float."""
    milhares = f"{centavos // 100:,}".replace(",", ".")
    return f"R$ {milhares},{centavos % 100:02d}"


def foto_ilegivel() -> Decisao:
    return Decisao(
        TipoDeResposta.FOTO_ILEGIVEL,
        "Não consegui ler a foto com segurança. Envie outra foto, com a nota inteira, "
        "reta, bem iluminada e sem tremer.",
    )


def decidir(
    nota: NotaLida, pergunta: str, alimentos_aprovados: bool = False
) -> Decisao:
    """Escolhe o caminho da resposta.

    `alimentos_aprovados` é verdadeiro depois que a pessoa confirmou, na revisão, os
    alimentos de uma nota que não é de mercado.
    """
    categoria = NOMES_DA_CATEGORIA[nota.categoria]
    alimentos = [
        i for i in nota.itens if i.alimento and i.situacao is SituacaoDoItem.CONFIRMADO
    ]
    nomes = _nomes(alimentos)

    if not pede_receita(pergunta):
        total = f" de {reais(nota.total_centavos)}" if nota.total_centavos else ""
        return Decisao(
            TipoDeResposta.RESUMO,
            f"Li uma nota fiscal de {categoria}{total}, com {len(nota.itens)} itens.",
            nomes,
        )

    if not alimentos:
        a_confirmar = [
            i.descricao
            for i in nota.itens
            if i.alimento and i.situacao is SituacaoDoItem.A_CONFIRMAR
        ]
        if a_confirmar:
            return Decisao(
                TipoDeResposta.CONFIRMAR_ALIMENTOS,
                "Antes da receita, confirme a leitura destes itens: "
                + ", ".join(a_confirmar)
                + ".",
                a_confirmar,
            )
        return Decisao(
            TipoDeResposta.SEM_ALIMENTOS,
            f"Esta é uma nota fiscal de {categoria} e não encontrei nela itens que possam "
            "ser usados numa receita.",
        )

    if nota.categoria is CategoriaDoEstabelecimento.MERCADO or alimentos_aprovados:
        return Decisao(TipoDeResposta.RECEITA, "", nomes)

    return Decisao(
        TipoDeResposta.CONFIRMAR_ALIMENTOS,
        f"Esta é uma nota fiscal de {categoria}, mas identifiquei "
        f"{'o item' if len(nomes) == 1 else 'os itens'} {', '.join(nomes)}, que "
        f"{'pode' if len(nomes) == 1 else 'podem'} ser usado{'' if len(nomes) == 1 else 's'} "
        "numa receita. Confirma que quer usar?",
        nomes,
    )


def pergunta_para_o_miau_ricio(pergunta: str, alimentos: list[str]) -> str:
    """Pergunta no formato que a busca do Miau-ricio encontra.

    Junta os nomes genéricos dos alimentos da nota e os alimentos que a pessoa citou na
    pergunta ("e arroz?"). O texto livre da pessoa não vai junto: misturado com a lista, ele
    tira a busca do limiar (RN11) nos testes de 30/11/2026.
    """
    nomes = nomes_genericos(pergunta, alimentos)
    if len(nomes) == 1:
        return f"Que receita posso fazer com {nomes[0]}?"
    return f"Que receita posso fazer com {', '.join(nomes[:-1])} e {nomes[-1]}?"


def nomes_genericos(pergunta: str, alimentos: list[str]) -> list[str]:
    """Nomes genéricos dos alimentos da nota mais os citados na pergunta, sem repetir.

    Os que a pessoa tirou ("sem banana") ficam de fora (spec 186).
    """
    from economia.leitura_documentos.dominio.classificacao import (
        alimentos_citados,
        alimentos_excluidos,
        nome_generico,
    )

    excluidos = set(alimentos_excluidos(pergunta))
    nomes: list[str] = []
    for nome in [nome_generico(a) for a in alimentos] + alimentos_citados(pergunta):
        if nome not in nomes and nome not in excluidos:
            nomes.append(nome)
    return nomes
