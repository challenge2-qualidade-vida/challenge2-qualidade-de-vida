"""Linha de comando da verificação de alegações (spec 79).

Uso:
    poetry run python -m economia.verificacao.cli avaliar \\
        --casos data/avaliacao/verificacao/casos_v1.json \\
        --saida data/avaliacao/verificacao/resultados_v1.json [--llm gemma3:12b]

Roda cada alegação pelo orquestrador (Research → Analysis → Validation → Communication), com
até 2 retornos e teto de 10 trechos, grava o resultado e imprime a tabela em Markdown. Com as
chaves do Langfuse, cada alegação vira um trace com um span por agente e as chamadas ao LLM
ligadas aos prompts.
"""

import argparse
import json
import os
import platform
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from economia.compartilhado.configuracao import Configuracao, obter_configuracao

AGENTE = "verificacao"
PROMPT_DE_ANALISE = "analise"
PROMPT_DE_VALIDACAO = "validacao"
PROMPT_DE_COMUNICACAO = "comunicacao"
# na avaliação, a mesma alegação gera a mesma análise
TEMPERATURA_DA_AVALIACAO = 0.0
SEMENTE_DA_AVALIACAO = 42


def descrever_maquina() -> str:
    return f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs lógicas"


def criar_pesquisar(configuracao: Configuracao):
    """Research Agent da #75: e5 e a coleção de evidências no Qdrant.

    A CLI é o ponto de entrada que monta as peças: chama o caso de uso da Pesquisa de
    evidências e entrega à avaliação as evidências já traduzidas para a verificação.
    """
    from economia.compartilhado.infraestrutura.embeddings_e5 import GeradorE5
    from economia.pesquisa_evidencias.aplicacao.pesquisar_evidencias import (
        PesquisarEvidencias,
    )
    from economia.pesquisa_evidencias.infraestrutura.pesquisador_qdrant import (
        PesquisadorQdrant,
    )
    from economia.pesquisa_evidencias.infraestrutura.repositorio_qdrant import (
        RepositorioQdrant,
    )
    from economia.verificacao.infraestrutura.pesquisa_de_evidencias import (
        PesquisaDeEvidencias,
    )

    pesquisador = PesquisadorQdrant(
        gerador=GeradorE5(dispositivo=configuracao.dispositivo_embeddings),
        repositorio=RepositorioQdrant.conectar(
            url=configuracao.qdrant_url,
            colecao=configuracao.colecao_pesquisa_evidencias,
        ),
    )
    return PesquisaDeEvidencias(PesquisarEvidencias(pesquisador).executar)


def criar_llm(configuracao: Configuracao, ao_gerar=None):
    from economia.compartilhado.infraestrutura.llm_ollama import ModeloOllama

    return ModeloOllama(
        url=configuracao.ollama_url,
        modelo=configuracao.ollama_modelo,
        contexto=configuracao.ollama_contexto,
        tempo_limite=configuracao.ollama_tempo_limite,
        saida_maxima=configuracao.ollama_saida_maxima,
        temperatura=TEMPERATURA_DA_AVALIACAO,
        semente=SEMENTE_DA_AVALIACAO,
        ao_gerar=ao_gerar,
    )


def criar_agentes(
    configuracao: Configuracao,
    llm,
    prompts,
    prompt_de_analise: str = PROMPT_DE_ANALISE,
    prompt_de_validacao: str = PROMPT_DE_VALIDACAO,
):
    """Analysis e Validation com os prompts do Langfuse.

    `analise` lê o rótulo `production`; `analise@v2`, outro rótulo.
    """
    from economia.verificacao.aplicacao.analisar_alegacao import AnalisarAlegacao
    from economia.verificacao.aplicacao.validar_analise import ValidarAnalise

    return (
        AnalisarAlegacao(llm, prompts.carregar(AGENTE, prompt_de_analise)),
        ValidarAnalise(
            llm,
            prompts.carregar(AGENTE, prompt_de_validacao),
            configuracao.limiar_confianca_verificacao,
        ),
    )


def criar_comunicar(llm, prompts, prompt_de_comunicacao: str = PROMPT_DE_COMUNICACAO):
    """Communication com o prompt do Langfuse (rótulo `production` por padrão)."""
    from economia.verificacao.aplicacao.comunicar_veredito import ComunicarVeredito

    return ComunicarVeredito(llm, prompts.carregar(AGENTE, prompt_de_comunicacao))


def criar_verificar_alegacao(configuracao: Configuracao, langfuse=None):
    """Orquestrador da verificação (#82) para a API: o grafo LangGraph com os quatro agentes.

    A busca vai sem o limiar de similaridade (spec 82, regra 6): quem decide se a evidência
    basta é o Validation. Com o Langfuse, cada verificação vira um trace com um span por nó, e
    as chamadas ao LLM entram como gerações ligadas à versão do prompt.
    """
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        RegistroDeGeracoes,
    )
    from economia.compartilhado.infraestrutura.prompts_langfuse import (
        PromptsDoLangfuse,
    )
    from economia.verificacao.aplicacao.orquestracao import ParametrosDaOrquestracao
    from economia.verificacao.aplicacao.verificar_alegacao import VerificarAlegacao
    from economia.verificacao.infraestrutura.grafo_langgraph import GrafoLangGraph
    from economia.verificacao.infraestrutura.observabilidade_langfuse import (
        ObservadorLangfuse,
    )

    prompts = PromptsDoLangfuse(langfuse)
    registro = RegistroDeGeracoes(langfuse, prompts.prompts_lidos) if langfuse else None
    llm = criar_llm(configuracao, ao_gerar=registro)
    analisar, validar = criar_agentes(configuracao, llm, prompts)
    parametros = ParametrosDaOrquestracao()
    return VerificarAlegacao(
        criar_pesquisar(configuracao),
        analisar,
        validar,
        criar_comunicar(llm, prompts),
        parametros=parametros,
        motor=GrafoLangGraph(parametros.maximo_de_retornos),
        observador=ObservadorLangfuse(langfuse) if langfuse else None,
    )


def mostrar_progresso_do_caso(n, total, r) -> None:
    marca = "ok " if r.acertou else "ERR"
    retornos = f"{r.retornos} retorno(s) {','.join(r.destinos)}" if r.retornos else ""
    print(
        f"[{n:>2}/{total}] {marca} {r.id:<5} esperada={r.esperada:<9} "
        f"obtida={r.obtida!s:<11} {'aprovada' if r.aprovado else 'reprovada'} "
        f"{r.segundos:6.1f} s {retornos}",
        flush=True,
    )


def gravar_resultado(dados: dict, resumo, saida: Path) -> None:
    from economia.verificacao.aplicacao.avaliacao import tabela_markdown

    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("\n" + tabela_markdown(resumo))
    print(f"\nResultado gravado em {saida}")


def avaliar_pela_api(
    args: argparse.Namespace, configuracao: Configuracao, casos
) -> None:
    """Avaliação de ponta a ponta (spec 140): cada alegação vai para a rota da API.

    Vale a configuração com que a API foi iniciada (o orquestrador com os prompts
    `production`); o resultado grava o LLM de `--llm` ou `OLLAMA_MODELO`, que o workflow
    passa igual para a API e para cá.
    """
    import uuid

    from economia.verificacao.aplicacao.avaliacao import resumir
    from economia.verificacao.infraestrutura.verificar_pela_api import VerificarPelaApi

    sessao = args.sessao or str(uuid.uuid4())
    pela_api = VerificarPelaApi(args.api_url, sessao=sessao)
    print(
        f"{len(casos)} alegações pela API {pela_api.url} | LLM {configuracao.ollama_modelo}"
        f" | sessão {sessao}",
        flush=True,
    )
    resultados = []
    for n, caso in enumerate(casos, start=1):
        resultado = pela_api.avaliar_caso(caso)
        resultados.append(resultado)
        mostrar_progresso_do_caso(n, len(casos), resultado)
    resumo = resumir(resultados)
    dados = {
        "caminho": "api",
        "api_url": pela_api.url,
        "sessao": sessao,
        "data": datetime.now(UTC).isoformat(timespec="seconds"),
        "maquina": descrever_maquina(),
        "casos_arquivo": str(args.casos),
        "modelo_llm": configuracao.ollama_modelo,
        "modelo_embeddings": configuracao.modelo_embeddings,
        "colecao": configuracao.colecao_pesquisa_evidencias,
        "limiar_confianca": configuracao.limiar_confianca_verificacao,
        "prompt_de_analise": PROMPT_DE_ANALISE,
        "prompt_de_validacao": PROMPT_DE_VALIDACAO,
        **asdict(resumo),
    }
    gravar_resultado(dados, resumo, args.saida)


def comando_avaliar(args: argparse.Namespace) -> None:
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        RegistroDeGeracoes,
        criar_cliente,
    )
    from economia.compartilhado.infraestrutura.prompts_langfuse import (
        PromptsDoLangfuse,
    )
    from economia.verificacao.aplicacao.avaliacao import (
        avaliar,
        carregar_casos,
    )

    configuracao = obter_configuracao()
    if args.llm:
        configuracao = configuracao.model_copy(update={"ollama_modelo": args.llm})
    casos = carregar_casos(args.casos)
    if args.limite_de_casos:
        casos = casos[: args.limite_de_casos]
    if args.api_url:
        avaliar_pela_api(args, configuracao, casos)
        return

    langfuse = criar_cliente(configuracao)
    prompts = PromptsDoLangfuse(langfuse)
    registro = RegistroDeGeracoes(langfuse, prompts.prompts_lidos) if langfuse else None
    llm = criar_llm(configuracao, ao_gerar=registro)
    analisar, validar = criar_agentes(
        configuracao, llm, prompts, args.prompt_analise, args.prompt_validacao
    )
    observador = None
    if langfuse:
        from economia.verificacao.infraestrutura.observabilidade_langfuse import (
            ObservadorLangfuse,
        )

        observador = ObservadorLangfuse(langfuse, tags=("verificacao", "avaliacao"))

    print(f"{len(casos)} alegações | LLM {configuracao.ollama_modelo}", flush=True)

    progresso = mostrar_progresso_do_caso

    resumo = avaliar(
        casos,
        criar_pesquisar(configuracao),
        analisar,
        validar,
        limite=args.limite,
        maximo_de_retornos=args.retornos,
        limite_maximo=args.limite_maximo,
        observador=observador,
        ao_progredir=progresso,
        comunicar=criar_comunicar(llm, prompts),
    )
    if langfuse:
        langfuse.flush()

    dados = {
        "data": datetime.now(UTC).isoformat(timespec="seconds"),
        "maquina": descrever_maquina(),
        "casos_arquivo": str(args.casos),
        "modelo_llm": configuracao.ollama_modelo,
        "modelo_embeddings": configuracao.modelo_embeddings,
        "colecao": configuracao.colecao_pesquisa_evidencias,
        "limiar_confianca": configuracao.limiar_confianca_verificacao,
        "limite_inicial": args.limite,
        "maximo_de_retornos": args.retornos,
        "limite_maximo": args.limite_maximo,
        "prompt_de_analise": args.prompt_analise,
        "prompt_de_validacao": args.prompt_validacao,
        "temperatura": TEMPERATURA_DA_AVALIACAO,
        "semente": SEMENTE_DA_AVALIACAO,
        "versoes_dos_prompts": dict(prompts.versoes),
        **asdict(resumo),
    }
    gravar_resultado(dados, resumo, args.saida)


PASTA_DA_BASE = Path("data/base-conhecimento")
PASTA_DAS_LICENCAS = "evidencias-licencas"


def ler_base(pasta: Path) -> tuple[list[dict], dict[str, str], set[str]]:
    """Fontes do manifesto, textos das licenças e PDFs locais (caminhos relativos à base)."""
    fontes = json.loads((pasta / "fontes.json").read_text(encoding="utf-8"))["fontes"]
    licencas = {
        p.name: p.read_text(encoding="utf-8", errors="ignore")
        for p in (pasta / PASTA_DAS_LICENCAS).glob("*.md")
    }
    pdfs = {
        p.relative_to(pasta).as_posix()
        for p in pasta.rglob("*.pdf")
        if p.relative_to(pasta).parts[0] != PASTA_DAS_LICENCAS
    }
    return fontes, licencas, pdfs


def comando_conferir_dados(args: argparse.Namespace) -> None:
    """Conferência dos dados da verificação (spec 140): casos, base de evidências e índice."""
    from economia.compartilhado.conferencia import Problema, formatar, gravar
    from economia.pesquisa_evidencias.aplicacao.conferencia_da_base import (
        conferir_indice,
        conferir_manifesto,
    )
    from economia.verificacao.aplicacao.conferencia_dos_dados import conferir_casos

    configuracao = obter_configuracao()
    casos = json.loads(args.casos.read_text(encoding="utf-8")).get("casos", [])
    conferencia = conferir_casos(casos)
    fontes, licencas, pdfs = ler_base(args.base)
    conferencia = conferencia.juntar(conferir_manifesto(fontes, licencas, pdfs))
    colecao = configuracao.colecao_pesquisa_evidencias
    from qdrant_client import QdrantClient

    from economia.pesquisa_evidencias.infraestrutura.repositorio_qdrant import (
        RepositorioQdrant,
    )

    cliente = QdrantClient(url=configuracao.qdrant_url, timeout=60)
    if cliente.collection_exists(colecao):
        indexados = RepositorioQdrant(cliente, colecao).resumo_por_arquivo()
        conferencia = conferencia.juntar(conferir_indice(fontes, indexados))
    else:
        conferencia.problemas.append(
            Problema("colecao_ausente", colecao, "a coleção não existe")
        )
    print(formatar(conferencia, f"Dados da verificação ({args.casos.name}, {colecao})"))
    gravar(conferencia, args.saida)
    if not conferencia.ok:
        raise SystemExit(1)


def comando_coletar_notas(args: argparse.Namespace) -> None:
    """Notas do juiz do veredito da avaliação pela API (spec 140)."""
    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        AVALIADOR_DO_VEREDITO,
    )
    from economia.compartilhado.infraestrutura.notas_langfuse import (
        acrescentar_notas_ao_resultado,
        formatar_notas,
    )
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        criar_cliente,
    )

    langfuse = criar_cliente(obter_configuracao())
    if langfuse is None:
        raise SystemExit("Configure LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY no .env")
    dados = json.loads(args.resultado.read_text(encoding="utf-8"))
    id_por_texto = {r["alegacao"]: r["id"] for r in dados.get("resultados", [])}
    notas = acrescentar_notas_ao_resultado(
        args.resultado,
        langfuse,
        AVALIADOR_DO_VEREDITO.observacao,
        "alegacao",
        id_por_texto,
        [AVALIADOR_DO_VEREDITO.nome],
        args.tempo_limite,
        args.intervalo,
    )
    print(formatar_notas(notas))
    print(f"\nNotas gravadas em {args.resultado} (campo juiz)")


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="economia.verificacao.cli")
    comandos = parser.add_subparsers(required=True)

    avaliar = comandos.add_parser(
        "avaliar",
        help="Roda Research → Analysis → Validation num conjunto de alegações",
    )
    avaliar.add_argument("--casos", type=Path, required=True)
    avaliar.add_argument("--saida", type=Path, required=True)
    avaliar.add_argument("--llm", help="Modelo do Ollama (padrão: OLLAMA_MODELO)")
    avaliar.add_argument(
        "--limite", type=int, default=5, help="Evidências na primeira busca (padrão 5)"
    )
    avaliar.add_argument(
        "--retornos", type=int, default=2, help="Limite de retornos por caso (padrão 2)"
    )
    avaliar.add_argument(
        "--limite-maximo",
        type=int,
        default=10,
        help="Teto da busca nos retornos ao Research, que dobram o limite (padrão 10)",
    )
    avaliar.add_argument(
        "--prompt-analise",
        default=PROMPT_DE_ANALISE,
        help="Prompt do Analysis no Langfuse: analise (production) ou analise@<rótulo>",
    )
    avaliar.add_argument(
        "--prompt-validacao",
        default=PROMPT_DE_VALIDACAO,
        help="Prompt do Validation no Langfuse: validacao (production) ou validacao@<rótulo>",
    )
    avaliar.add_argument(
        "--limite-de-casos", type=int, help="Roda só os primeiros N casos (piloto)"
    )
    avaliar.add_argument(
        "--api-url",
        help="Avalia pela API (ex.: http://127.0.0.1:8010), com as mesmas métricas (spec 140)",
    )
    avaliar.add_argument(
        "--sessao",
        help="UUID v4 da sessão no Langfuse (padrão: um novo por execução; só com --api-url)",
    )
    avaliar.set_defaults(funcao=comando_avaliar)

    conferir = comandos.add_parser(
        "conferir-dados",
        help="Confere os casos, a base de evidências e o índice (spec 140)",
    )
    conferir.add_argument(
        "--casos", type=Path, default=Path("data/avaliacao/verificacao/casos_v1.json")
    )
    conferir.add_argument("--base", type=Path, default=PASTA_DA_BASE)
    conferir.add_argument("--saida", type=Path, help="Grava a conferência em JSON")
    conferir.set_defaults(funcao=comando_conferir_dados)

    notas = comandos.add_parser(
        "coletar-notas-do-juiz",
        help="Acrescenta ao resultado da avaliação pela API as notas do juiz (spec 140)",
    )
    notas.add_argument("--resultado", type=Path, required=True)
    notas.add_argument("--tempo-limite", type=float, default=900)
    notas.add_argument("--intervalo", type=float, default=30)
    notas.set_defaults(funcao=comando_coletar_notas)
    return parser


def main(argv: list[str] | None = None) -> None:
    from economia.compartilhado.infraestrutura.prompts_langfuse import (
        PromptIndisponivel,
    )

    args = criar_parser().parse_args(argv)
    try:
        args.funcao(args)
    except PromptIndisponivel as erro:
        raise SystemExit(str(erro)) from erro


if __name__ == "__main__":
    main()
