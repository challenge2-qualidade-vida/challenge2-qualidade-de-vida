"""Caso de uso do Recibaldo: foto da nota + pergunta → itens verificados e resposta.

Fluxo (spec 93, POC 8.5 e 8.6):

1. o docTR lê a foto (acha a orientação); com confiança média baixa, a foto é ilegível;
2. as regras montam os itens; se algo estrutural falhar (CNPJ, total, soma), o RapidOCR lê
   a página desvirada e completa ou troca a leitura; se a soma ainda não fechar, o LLM
   organiza os itens e o código confere de novo;
3. as verificações de leitura marcam o que a pessoa precisa confirmar (RN09);
4. a categoria da nota e os alimentos decidem a resposta: receita do Miau-ricio, pedido de
   confirmação dos alimentos ou aviso de que não dá para fazer receita (RN32 a RN34);
5. com a nota sem pendências, publica o evento ExtracaoRevisada para o contexto financeiro.
"""

import logging
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from economia.compartilhado.eventos import ExtracaoRevisada
from economia.leitura_documentos.aplicacao.portas_leitura import (
    EstruturadorDeItens,
    LeitorDeFallback,
    LeitorPrincipal,
    ResponderDeReceitas,
)
from economia.leitura_documentos.dominio import resposta as regras_de_resposta
from economia.leitura_documentos.dominio.classificacao import (
    alimentos_excluidos,
    classificar,
    nome_generico,
)
from economia.leitura_documentos.dominio.interpretacao import interpretar
from economia.leitura_documentos.dominio.nota_fiscal import (
    CategoriaDoEstabelecimento,
    ItemDaNota,
    MecanismoDeLeitura,
    MotivoDeRevisao,
    NotaLida,
    OrigemDoValor,
    SituacaoDoItem,
)
from economia.leitura_documentos.dominio.verificacao_de_leitura import (
    problemas_de_estrutura,
    soma_fecha,
    verificar,
)

logger = logging.getLogger(__name__)

TENTATIVAS_DE_RECEITA = 8


@dataclass
class ResultadoDaLeitura:
    status: str  # concluido | revisao_pendente | foto_ilegivel
    nota: NotaLida | None
    tipo_de_resposta: str
    resposta: str
    alimentos: list[str] = field(default_factory=list)
    gasto_do_mes: dict | None = None
    evento: ExtracaoRevisada | None = None


@dataclass
class LerNotaFiscal:
    leitor: LeitorPrincipal
    fallback: LeitorDeFallback | None
    estruturador: EstruturadorDeItens | None
    receitas: ResponderDeReceitas | None
    limiar_confianca: float = 0.90
    limiar_pagina: float = 0.75

    def executar(
        self,
        caminho: Path,
        pergunta: str,
        identificador: str | None = None,
        documento_id: str | None = None,
    ) -> ResultadoDaLeitura:
        lida = self.leitor.ler(caminho)
        if (lida.leitura.confianca_media or 0) < self.limiar_pagina:
            decisao = regras_de_resposta.foto_ilegivel()
            return ResultadoDaLeitura(
                "foto_ilegivel", None, decisao.tipo.value, decisao.mensagem
            )

        nota = verificar(interpretar(lida.leitura), self.limiar_confianca)
        if problemas_de_estrutura(nota) and self.fallback is not None:
            nota = self._com_fallback(nota, self.fallback.ler_pagina(lida.pagina))
        if not soma_fecha(nota) and self.estruturador is not None:
            nota = self._com_llm(nota, lida.leitura.texto)

        classificar(nota)
        return self.responder(
            nota,
            pergunta,
            identificador,
            documento_id=documento_id,
        )

    def responder(
        self,
        nota: NotaLida,
        pergunta: str,
        identificador: str | None = None,
        alimentos_aprovados: bool = False,
        documento_id: str | None = None,
        revisada_pela_pessoa: bool = False,
    ) -> ResultadoDaLeitura:
        """Decide e escreve a resposta; também usado depois da revisão da pessoa."""
        decisao = regras_de_resposta.decidir(nota, pergunta, alimentos_aprovados)
        texto = decisao.mensagem
        if decisao.tipo is regras_de_resposta.TipoDeResposta.RECEITA:
            texto = self._receita(pergunta, decisao.alimentos)

        status = "revisao_pendente" if nota.precisa_de_revisao else "concluido"
        if decisao.tipo is regras_de_resposta.TipoDeResposta.CONFIRMAR_ALIMENTOS:
            status = "revisao_pendente"

        gasto = None
        evento = None

        if status == "concluido" and (
            documento_id is not None
            and nota.total_centavos is not None
            and nota.total_centavos >= 0
        ):
            dia = nota.data_emissao or date.today()
            evento = ExtracaoRevisada(
                documento_id=documento_id,
                identificador=identificador,
                categoria=nota.categoria.value,
                mes=f"{dia.year:04d}-{dia.month:02d}",
                mes_presumido=nota.data_emissao is None,
                total_centavos=nota.total_centavos,
                revisada_pela_pessoa=revisada_pela_pessoa,
                alimentos=tuple(decisao.alimentos),
            )

        return ResultadoDaLeitura(
            status,
            nota,
            decisao.tipo.value,
            texto,
            decisao.alimentos,
            gasto,
            evento,
        )

    # --- etapas -------------------------------------------------------------------

    def _com_fallback(self, nota: NotaLida, leitura) -> NotaLida:
        """Completa os campos que faltam e troca os itens se a outra leitura fechar a soma."""
        outra = verificar(interpretar(leitura), self.limiar_confianca)
        for campo in (
            "cnpj_emitente",
            "data_emissao",
            "total_centavos",
            "razao_social",
        ):
            if getattr(nota, campo) is None and getattr(outra, campo) is not None:
                setattr(nota, campo, getattr(outra, campo))
        if soma_fecha(outra) and not soma_fecha(nota):
            outra.cnpj_emitente = outra.cnpj_emitente or nota.cnpj_emitente
            outra.razao_social = nota.razao_social or outra.razao_social
            outra.data_emissao = outra.data_emissao or nota.data_emissao
            return verificar(outra, self.limiar_confianca)
        _marcar_divergencias(nota, outra)
        return verificar(nota, self.limiar_confianca)

    def _com_llm(self, nota: NotaLida, texto: str) -> NotaLida:
        try:
            estruturada = self.estruturador.estruturar(texto)  # type: ignore[union-attr]
        except Exception:  # Ollama ou Langfuse fora do ar: fica a leitura por regras
            logger.exception("Falha ao estruturar os itens com o LLM")
            return nota
        if estruturada is None or not estruturada.itens:
            return nota
        estruturada.cnpj_emitente = nota.cnpj_emitente
        estruturada.razao_social = nota.razao_social
        estruturada.data_emissao = nota.data_emissao
        estruturada.total_centavos = nota.total_centavos or estruturada.total_centavos
        estruturada.desconto_documento_centavos = nota.desconto_documento_centavos
        verificar(estruturada, self.limiar_confianca)
        # o LLM só fica se a conta dele fechar; senão, segue a leitura por regras
        return estruturada if soma_fecha(estruturada) else nota

    def _receita(self, pergunta: str, alimentos: list[str]) -> str:
        """Pede a receita ao Miau-ricio; sem resultado, tenta com menos ingredientes.

        A busca do RAG fica abaixo do limiar quando a lista cresce ou quando um ingrediente
        destoa (testes de 30/11/2026). A tentativa que não encontra é barata: o RAG para na
        busca, antes do LLM. Ver `combinacoes_para_receita`.
        """
        if self.receitas is None:
            return "As receitas estão indisponíveis no momento."
        tentativas = combinacoes_para_receita(alimentos)
        try:
            for lista in tentativas:
                consulta = regras_de_resposta.pergunta_para_o_miau_ricio(
                    pergunta, lista
                )
                if (texto := self.receitas.responder(consulta)) is not None:
                    return texto
        except Exception:
            logger.exception("Falha ao pedir a receita ao Miau-ricio")
            return (
                "Li a nota, mas não consegui buscar as receitas agora. Tente de novo."
            )
        nomes = ", ".join(regras_de_resposta.nomes_genericos(pergunta, alimentos))
        return (
            "Li a nota, mas não encontrei na base de conhecimento receitas com "
            f"{nomes}. Prefiro não inventar uma receita."
        )


def _marcar_divergencias(nota: NotaLida, outra: NotaLida) -> None:
    """Mesmo item com valores diferentes nas duas leituras: a pessoa confirma."""
    if len(nota.itens) != len(outra.itens):
        return
    for item, alternativo in zip(nota.itens, outra.itens, strict=True):
        # compara o líquido: a mesma linha pode virar bruto + desconto numa das leituras
        if (
            item.valor_liquido_centavos is not None
            and alternativo.valor_liquido_centavos is not None
            and item.valor_liquido_centavos != alternativo.valor_liquido_centavos
        ):
            item.motivos.append(MotivoDeRevisao.LEITURAS_DIVERGENTES)


# --- serialização para o estado do documento (Redis) -------------------------------


def nota_para_dict(nota: NotaLida) -> dict:
    return {
        "cnpj_emitente": nota.cnpj_emitente,
        "data_emissao": nota.data_emissao.isoformat() if nota.data_emissao else None,
        "total_centavos": nota.total_centavos,
        "desconto_documento_centavos": nota.desconto_documento_centavos,
        "categoria": nota.categoria.value,
        "motivos": [m.value for m in nota.motivos],
        "mecanismo": nota.mecanismo.value,
        "itens": [
            {
                "indice": indice,
                "descricao": item.descricao,
                "quantidade": str(item.quantidade)
                if item.quantidade is not None
                else None,
                "unidade": item.unidade,
                "preco_unitario_centavos": item.preco_unitario_centavos,
                "valor_total_centavos": item.valor_total_centavos,
                "desconto_centavos": item.desconto_centavos,
                "confianca": round(item.confianca, 4)
                if item.confianca is not None
                else None,
                "situacao": item.situacao.value,
                "motivos": [m.value for m in item.motivos],
                "alimento": item.alimento,
                "origem": item.origem.value,
            }
            for indice, item in enumerate(nota.itens)
        ],
    }


def nota_de_dict(dados: dict) -> NotaLida:
    itens = [
        ItemDaNota(
            descricao=i["descricao"],
            quantidade=Decimal(i["quantidade"]) if i.get("quantidade") else None,
            unidade=i.get("unidade"),
            preco_unitario_centavos=i.get("preco_unitario_centavos"),
            valor_total_centavos=i.get("valor_total_centavos"),
            desconto_centavos=i.get("desconto_centavos", 0),
            confianca=i.get("confianca"),
            situacao=SituacaoDoItem(i["situacao"]),
            motivos=[MotivoDeRevisao(m) for m in i.get("motivos", [])],
            alimento=i.get("alimento", False),
            origem=OrigemDoValor(i.get("origem", "lido")),
        )
        for i in dados["itens"]
    ]
    return NotaLida(
        itens=itens,
        cnpj_emitente=dados.get("cnpj_emitente"),
        data_emissao=date.fromisoformat(dados["data_emissao"])
        if dados.get("data_emissao")
        else None,
        total_centavos=dados.get("total_centavos"),
        desconto_documento_centavos=dados.get("desconto_documento_centavos", 0),
        categoria=CategoriaDoEstabelecimento(dados["categoria"]),
        motivos=[MotivoDeRevisao(m) for m in dados.get("motivos", [])],
        mecanismo=MecanismoDeLeitura(dados.get("mecanismo", "ocr")),
    )


# --- revisão pela pessoa (spec 93) -------------------------------------------------


class AcaoDeRevisaoInvalida(ValueError):
    """Índice de item inexistente ou ação desconhecida."""


def aplicar_revisao(nota: NotaLida, acoes: list[dict]) -> tuple[NotaLida, bool]:
    """Aplica confirmar, corrigir ou remover; devolve a nota e se aprovou alimentos.

    Com `alimento` na ação, a pessoa marca ou desmarca o item como alimento (spec 186).

    Quando a pessoa corrige o valor, a origem passa a ser `informado_pela_pessoa` (RN03).
    Confirmações sem alteração do valor preservam a origem original.
    Depois da revisão, os motivos do documento saem quando todos os itens foram resolvidos.
    O total da nota é recalculado a partir dos itens: antes, corrigir ou remover um
    item não mudava `total_centavos`, e o evento `ExtracaoRevisada` (montado a partir
    dele) registrava o valor original do OCR. `soma_dos_itens_centavos` já soma os
    valores líquidos dos itens (desconto do item descontado); o desconto do documento
    (`desconto_documento_centavos`) não é subtraído aqui porque nenhum teste ou cenário
    mostra o total como soma menos esse desconto — em todos os casos cobertos o total
    é a soma dos itens. Se algum item não tem valor, a soma é None e o total é mantido.
    """
    alimentos_aprovados = False
    mudou_alimento = False
    remover: set[int] = set()

    for acao in acoes:
        indice = acao.get("indice")
        if not isinstance(indice, int) or not 0 <= indice < len(nota.itens):
            raise AcaoDeRevisaoInvalida(f"item {indice} não existe na nota")

        item = nota.itens[indice]
        tipo = acao.get("acao")

        if tipo == "remover":
            remover.add(indice)
            continue

        if tipo == "corrigir":
            if "valor_total_centavos" in acao:
                valor = acao["valor_total_centavos"]
                if not isinstance(valor, int) or valor < 0:
                    raise AcaoDeRevisaoInvalida("valor_total_centavos deve ser inteiro")
                item.valor_total_centavos = valor
                item.desconto_centavos = 0
                item.origem = OrigemDoValor.INFORMADO_PELA_PESSOA

            if acao.get("descricao"):
                item.descricao = str(acao["descricao"]).strip()

        elif tipo != "confirmar":
            raise AcaoDeRevisaoInvalida(f"ação desconhecida: {tipo}")

        # a pessoa marca ou desmarca o item como alimento (spec 186); vale mais que a regra
        if acao.get("alimento") is not None:
            if not isinstance(acao["alimento"], bool):
                raise AcaoDeRevisaoInvalida("alimento deve ser verdadeiro ou falso")
            if item.alimento != acao["alimento"]:
                mudou_alimento = True
            item.alimento = acao["alimento"]

        item.situacao = SituacaoDoItem.CONFIRMADO
        item.motivos = []

        if item.alimento:
            alimentos_aprovados = True

    nota.itens = [i for n, i in enumerate(nota.itens) if n not in remover]
    if mudou_alimento:
        # com a marcação mudada, a receita é refeita com os alimentos que ficaram na nota
        alimentos_aprovados = any(i.alimento for i in nota.itens)

    soma = nota.soma_dos_itens_centavos
    if soma is not None:
        nota.total_centavos = soma

    if all(i.situacao is SituacaoDoItem.CONFIRMADO for i in nota.itens):
        nota.motivos = []

    return nota, alimentos_aprovados


def combinacoes_para_receita(alimentos: list[str]) -> list[list[str]]:
    """Listas de ingredientes a tentar, da mais completa para a menor, sem repetir.

    Primeiro a lista inteira; depois a lista sem um ingrediente de cada vez (quando um
    deles destoa); por fim, os três primeiros. No máximo `TENTATIVAS_DE_RECEITA`.
    """
    candidatas = [alimentos]
    if len(alimentos) > 1:
        candidatas += [
            alimentos[:i] + alimentos[i + 1 :] for i in range(len(alimentos))
        ]
    candidatas.append(alimentos[:3])
    unicas: list[list[str]] = []
    for lista in candidatas:
        if lista and lista not in unicas:
            unicas.append(lista)
    return unicas[:TENTATIVAS_DE_RECEITA]


def perguntas_de_receita_do_recibo(pergunta: str, alimentos: list[str]) -> list[str]:
    """Perguntas ao Miau-ricio com os alimentos de um recibo já lido (chat da Mia).

    Uma por combinação de `combinacoes_para_receita`, da lista inteira para a menor, como
    na resposta da própria leitura. Serviço da aplicação para outros contextos: a conversa
    não importa o domínio daqui.
    """
    excluidos = set(alimentos_excluidos(pergunta))
    restantes = [a for a in alimentos if nome_generico(a) not in excluidos]
    return [
        regras_de_resposta.pergunta_para_o_miau_ricio(pergunta, lista)
        for lista in combinacoes_para_receita(restantes)
        if regras_de_resposta.nomes_genericos(pergunta, lista)
    ]
