"""API HTTP do EconoMIA: a rota de saúde, a pergunta ao Miau-ricio (RAG, #24), a
pesquisa de evidências (#75, em `evidencias.py`), a verificação de alegações (#82, em
`verificacoes.py`) e a entrada de documentos (#92, em `documentos.py`).

Rodar: poetry run uvicorn economia.api.app:app --port 8000
Documentação interativa: http://localhost:8000/docs
"""

import logging
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated, Literal, Protocol

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from starlette.exceptions import HTTPException as ErroHttp

from economia.api.auth import id_da_conta_logada
from economia.api.auth import roteador as roteador_de_auth
from economia.api.avaliacoes import emitir, obter_registro_de_respostas
from economia.api.avaliacoes import roteador as roteador_de_avaliacoes
from economia.api.buscas_de_receitas import roteador as roteador_de_buscas_de_receitas
from economia.api.consentimento import exigir_consentimento
from economia.api.consentimento import roteador as roteador_de_consentimento
from economia.api.conversas import roteador as roteador_de_conversas
from economia.api.documentos import roteador as roteador_de_documentos
from economia.api.evidencias import criar_problema
from economia.api.evidencias import roteador as roteador_de_evidencias
from economia.api.financas import roteador as roteador_de_financas
from economia.api.historico import guardar as guardar_no_historico
from economia.api.historico import obter_historico
from economia.api.historico import roteador as roteador_de_historico
from economia.api.observabilidade import ObservadorDePerguntas
from economia.api.requisicoes import registrar_e_limitar
from economia.api.saude import roteador as roteador_de_saude
from economia.api.verificacoes import roteador as roteador_de_verificacoes
from economia.compartilhado.infraestrutura.incidentes import (
    registrar_dependencia_indisponivel,
)
from economia.compartilhado.infraestrutura.prompts_langfuse import PromptIndisponivel
from economia.conversa.aplicacao.avaliar_resposta import RegistroDeRespostas
from economia.conversa.aplicacao.contas import HistoricoDeConversas
from economia.conversa.dominio.avaliacao_da_pessoa import AgenteAvaliado
from economia.conversa.dominio.identificadores import (
    IdentificadorAnonimo,
    IdentificadorDaConversa,
)
from economia.receitas.dominio.modelos import RespostaComFontes

logger = logging.getLogger(__name__)

INDISPONIVEL = "O Miau-ricio está indisponível agora. Tente de novo em instantes."


class CasoDeUsoDeResposta(Protocol):
    def responder(self, pergunta: str) -> RespostaComFontes: ...


class PerguntaDeConhecimento(BaseModel):
    pergunta: str = Field(
        min_length=1,
        max_length=500,
        examples=["Como guardar folhas verdes na geladeira?"],
    )

    @field_validator("pergunta", mode="before")
    @classmethod
    def sem_espacos_nas_pontas(cls, valor: object) -> object:
        return valor.strip() if isinstance(valor, str) else valor


class FonteDaResposta(BaseModel):
    numero: int = Field(description="Número usado no texto: [1], [2]...")
    titulo: str
    descricao: str = Field(description="Citação completa, montada pelo código (RN10)")
    url: str | None
    licenca: str | None
    tipo: Literal["receita", "conhecimento"]


class TrechoDaBusca(BaseModel):
    posicao: int = Field(description="Posição na lista enviada ao LLM (1 = primeiro)")
    titulo: str
    tipo: Literal["receita", "conhecimento"]
    origem: str = Field(description="Documento-fonte do trecho")
    documento_id: str | None = Field(
        default=None,
        description="Identificador do documento na base (usado pela avaliação, spec 140)",
    )
    secao: str | None = Field(default=None, description="Seção do documento, se houver")
    score: float = Field(description="Similaridade de cosseno com a pergunta (0 a 1)")
    acima_do_limiar: bool
    fonte: int | None = Field(
        description="Número da fonte na resposta, se o trecho foi citado"
    )
    resumo: str = Field(description="Começo do conteúdo do trecho")


class IngredientesQueFaltam(BaseModel):
    receita: str
    ingredientes: list[str]


class SugestaoDeReceita(BaseModel):
    titulo: str
    usa: list[str] = Field(description="Ingredientes da pessoa que a receita usa")
    faltam: list[str] = Field(
        description="Ingredientes da receita que a pessoa não citou"
    )
    fonte: str = Field(description="Citação completa, montada pelo código (RN10)")
    url: str | None
    licenca: str | None
    receita: str = Field(
        default="",
        description="Texto da receita na base: ingredientes e modo de preparo",
    )
    lista_completa: bool = Field(
        default=True,
        description="Falso quando a lista da base não permite contar o que falta",
    )
    comparada: bool = Field(
        default=True,
        description="Falso quando a pessoa não disse quais ingredientes tem",
    )
    numero: int | None = Field(
        default=None, description="Número da fonte da receita na resposta, se citada"
    )


class RespostaDaPergunta(BaseModel):
    texto: str
    encontrou: bool
    fontes: list[FonteDaResposta]
    ingredientes_disponiveis: list[str]
    faltando: list[IngredientesQueFaltam]
    trechos_recuperados: list[TrechoDaBusca] = Field(
        description="Evidência da busca: trechos com o score, citados ou não"
    )
    limiar: float | None = Field(description="Score mínimo para um trecho ser usado")
    segundos: float
    sugestoes: list[SugestaoDeReceita] = Field(
        default_factory=list,
        description="Receitas mais próximas quando nenhuma usa todos os ingredientes "
        "(só com encontrou falso)",
    )
    receitas: list[SugestaoDeReceita] = Field(
        default_factory=list,
        description="As receitas citadas na resposta, com o texto completo (spec 186)",
    )
    id_da_resposta: str | None = Field(
        default=None,
        description="Identificador da resposta, para a pessoa avaliar se ela foi útil",
    )


TAMANHO_DO_RESUMO = 280


def _resumo(texto: str) -> str:
    """Normaliza e limita o resumo sem cortar palavras ao meio."""

    texto = " ".join(texto.split())

    if len(texto) <= TAMANHO_DO_RESUMO:
        return texto

    trecho = texto[:TAMANHO_DO_RESUMO].rsplit(" ", 1)[0]
    return trecho + "…"


def texto_da_receita(conteudo: str) -> str:
    """Conteúdo da receita sem a linha do título ("# Bolo de Arroz"), que a tela já mostra."""
    linhas = conteudo.strip().splitlines()
    if linhas and linhas[0].startswith("#"):
        linhas = linhas[1:]
    return "\n".join(linhas).strip()


def _sugestao(sugestao, numero: int | None = None) -> SugestaoDeReceita:
    from economia.receitas.aplicacao.responder_pergunta import formatar_fonte

    trecho = sugestao.receita.trecho
    return SugestaoDeReceita(
        titulo=trecho.titulo,
        usa=list(sugestao.usa),
        faltam=list(sugestao.faltam),
        fonte=formatar_fonte(sugestao.receita),
        url=trecho.fonte.url,
        licenca=trecho.fonte.licenca,
        receita=texto_da_receita(trecho.conteudo),
        lista_completa=sugestao.lista_completa,
        comparada=sugestao.comparada,
        numero=numero,
    )


def para_a_api(
    resposta: RespostaComFontes, segundos: float, limiar: float | None = None
) -> RespostaDaPergunta:
    """Converte a resposta do caso de uso no formato da API, com as fontes numeradas."""
    from economia.receitas.aplicacao.responder_pergunta import formatar_fonte

    titulos = {r.trecho.id: r.trecho.titulo for r in resposta.trechos}
    numero_da_fonte = {r.trecho.id: n for n, r in enumerate(resposta.trechos, start=1)}

    return RespostaDaPergunta(
        texto=resposta.texto,
        encontrou=resposta.encontrou,
        fontes=[
            FonteDaResposta(
                numero=n,
                titulo=r.trecho.titulo,
                descricao=formatar_fonte(r),
                url=r.trecho.fonte.url,
                licenca=r.trecho.fonte.licenca,
                tipo=r.trecho.tipo.value,
            )
            for n, r in enumerate(resposta.trechos, start=1)
        ],
        ingredientes_disponiveis=list(resposta.ingredientes_disponiveis),
        faltando=[
            IngredientesQueFaltam(
                receita=titulos.get(id, id),
                ingredientes=list(itens),
            )
            for id, itens in resposta.faltando
        ],
        sugestoes=[_sugestao(s) for s in resposta.sugestoes],
        receitas=[
            _sugestao(s, numero_da_fonte.get(s.receita.trecho.id))
            for s in resposta.receitas_citadas
        ],
        trechos_recuperados=[
            TrechoDaBusca(
                posicao=n,
                titulo=r.trecho.titulo,
                tipo=r.trecho.tipo.value,
                origem=r.trecho.fonte.titulo,
                documento_id=r.trecho.documento_id,
                secao=r.trecho.secao,
                score=round(r.score, 4),
                acima_do_limiar=limiar is None or r.score >= limiar,
                fonte=numero_da_fonte.get(r.trecho.id),
                resumo=_resumo(r.trecho.conteudo),
            )
            for n, r in enumerate(resposta.recuperados, start=1)
        ],
        limiar=limiar,
        segundos=round(segundos, 1),
    )


@lru_cache
def obter_langfuse():
    """Cliente do Langfuse, ou `None` sem as chaves. Um por processo."""
    from economia.compartilhado.configuracao import obter_configuracao
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        criar_cliente,
    )

    return criar_cliente(obter_configuracao())


@lru_cache
def _fabrica_do_caso_de_uso():
    """Componentes pesados (modelo e5, Qdrant, LLM), criados uma vez por processo."""
    from economia.compartilhado.configuracao import obter_configuracao
    from economia.receitas.cli import criar_fabrica_da_api

    return criar_fabrica_da_api(obter_configuracao(), obter_langfuse())


def obter_caso_de_uso(
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> CasoDeUsoDeResposta:
    """Caso de uso de cada pergunta, com os prompts do Langfuse (rótulo `production`).

    Com o Langfuse, a busca e as chamadas ao LLM entram no registro de cada pergunta. A
    coleção é a da variante da pessoa: a da produção ou a do canário (spec 179).
    """
    from economia.api.canario import colecao_e_variante
    from economia.conversa.dominio.identificadores import uuid_v4

    colecao, variante = colecao_e_variante(uuid_v4(identificador_anonimo))
    caso = _fabrica_do_caso_de_uso()(colecao)
    caso.variante = variante
    return caso


def obter_observador() -> ObservadorDePerguntas:
    return ObservadorDePerguntas(obter_langfuse())


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    """Na subida: os logs em JSON (G10), quando ligados, e o log de início."""
    from economia.compartilhado.configuracao import obter_configuracao
    from economia.compartilhado.infraestrutura.logs import configurar_logs

    configuracao = obter_configuracao()
    if configuracao.logs_em_json:
        configurar_logs(
            configuracao.langfuse_ambiente,
            configuracao.versao,
            configuracao.nivel_de_log,
        )
    logger.info(
        "API iniciada",
        extra={
            "evento": "aplicacao_iniciada",
            "llm": configuracao.ollama_modelo,
            "colecao": configuracao.colecao,
            "prompt_de_resposta": configuracao.prompt_de_resposta,
        },
    )
    yield


app = FastAPI(
    lifespan=ciclo_de_vida,
    title="EconoMIA",
    description=(
        "API do EconoMIA: a pergunta ao Miau-ricio (RAG de receitas e alimentação), "
        "a pesquisa de evidências, a verificação de alegações, a entrada de documentos e o "
        "chat da Mia."
    ),
    version="0.1.0",
)

app.middleware("http")(registrar_e_limitar)
app.include_router(roteador_de_saude)
app.include_router(roteador_de_consentimento)
app.include_router(roteador_de_auth)
app.include_router(roteador_de_historico)
app.include_router(roteador_de_avaliacoes)
app.include_router(roteador_de_buscas_de_receitas)
app.include_router(roteador_de_evidencias)
app.include_router(roteador_de_verificacoes)
app.include_router(roteador_de_documentos)
app.include_router(roteador_de_conversas)
app.include_router(roteador_de_financas)


@app.exception_handler(ErroHttp)
def erro_http(request: Request, erro: ErroHttp) -> JSONResponse:
    """Os erros HTTP das rotas fora da `RotaComProblemDetails` também saem em Problem
    Details (RFC 9457), com o campo `detail` que o frontend já lê."""
    from http import HTTPStatus

    return criar_problema(
        request,
        status=erro.status_code,
        titulo=HTTPStatus(erro.status_code).phrase,
        detalhe=str(erro.detail),
        headers=getattr(erro, "headers", None),
    )


@app.exception_handler(PromptIndisponivel)
def prompt_indisponivel(request: Request, erro: PromptIndisponivel) -> JSONResponse:
    """Sem o Langfuse e sem a cópia local do prompt, o Miau-ricio fica indisponível."""
    logger.error(
        "Prompt indisponível: %s", erro, extra={"evento": "prompt_indisponivel"}
    )
    return criar_problema(
        request, status=503, titulo="Service Unavailable", detalhe=INDISPONIVEL
    )


@app.get("/saude", tags=["saúde"])
@app.get("/health", tags=["saúde"])
def saude() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    "/api/v1/receitas/perguntas",
    tags=["receitas"],
    summary="Pergunta ao Miau-ricio",
    responses={503: {"description": INDISPONIVEL}},
    dependencies=[Depends(exigir_consentimento)],
)
def perguntar(
    entrada: PerguntaDeConhecimento,
    caso: Annotated[CasoDeUsoDeResposta, Depends(obter_caso_de_uso)],
    observador: Annotated[ObservadorDePerguntas, Depends(obter_observador)],
    respostas: Annotated[RegistroDeRespostas, Depends(obter_registro_de_respostas)],
    historico: Annotated[HistoricoDeConversas, Depends(obter_historico)],
    conta_id: Annotated[str | None, Depends(id_da_conta_logada)],
    identificador_anonimo: Annotated[
        str | None,
        Header(
            alias="X-Identificador-Anonimo",
            description="UUID v4 gerado no navegador; outros valores são ignorados",
        ),
    ] = None,
    conversa: Annotated[
        str | None,
        Header(alias="X-Conversa", description="UUID v4 da conversa"),
    ] = None,
) -> RespostaDaPergunta:
    """Responde com os trechos da base de conhecimento e as fontes (RN10).

    Sem informação na base, `encontrou` é falso e o texto diz que não encontrou (RN11).
    Pergunta sobre preço atual recebe o aviso da RN04.
    """
    inicio = time.perf_counter()

    with observador.registrar(
        entrada.pergunta,
        IdentificadorAnonimo.ler(identificador_anonimo),
        IdentificadorDaConversa.ler(conversa),
        variante=getattr(caso, "variante", None),
    ) as registro:
        try:
            resposta = caso.responder(entrada.pergunta)
        except Exception as erro:  # Qdrant ou Ollama fora do ar, tempo esgotado
            registrar_dependencia_indisponivel(erro, "miau-ricio.pergunta")
            registro.falhar(erro, time.perf_counter() - inicio)
            raise HTTPException(status_code=503, detail=INDISPONIVEL) from erro

        segundos = time.perf_counter() - inicio
        saida = para_a_api(resposta, segundos, getattr(caso, "limiar", None))
        saida.id_da_resposta = emitir(
            respostas, AgenteAvaliado.MIAU_RICIO, entrada.pergunta, registro.trace_id
        )
        guardar_no_historico(
            historico,
            conta_id,
            AgenteAvaliado.MIAU_RICIO.value,
            entrada.pergunta,
            saida.texto,
            {"receitas": saida.model_dump(mode="json")},
        )
        registro.concluir(
            entrada.pergunta,
            saida,
            segundos,
            [r.trecho.conteudo for r in resposta.recuperados],
        )

    return saida
