"""Linha de comando do RAG de receitas.

Uso:
    poetry run python -m economia.receitas.cli indexar [--modelo e5|qwen3] [--recriar] [--amostra 400]
    poetry run python -m economia.receitas.cli perguntar "o que faço com arroz e ovo?"
    poetry run python -m economia.receitas.cli comparar [--amostra 400] [--saida arquivo.json]
    poetry run python -m economia.receitas.cli avaliar-respostas --saida arquivo.json [--modo rag|puro] [--llm gemma3:12b]
    poetry run python -m economia.receitas.cli comparar-execucoes ANTES.json DEPOIS.json
"""

import argparse
import sys
from pathlib import Path

from economia.compartilhado.configuracao import Configuracao, obter_configuracao

PASTA_DE_DADOS = Path("data/raw")
ARQUIVO_AFRODITE = PASTA_DE_DADOS / "receitas/afrodite.json"
ARQUIVO_RECIPENLG = PASTA_DE_DADOS / "receitas/recipenlg_0000.parquet"
PASTA_DE_ORIENTACAO = PASTA_DE_DADOS / "orientacao"
PASTA_DE_AVALIACAO = Path("data/avaliacao")
ARQUIVO_DE_PERGUNTAS = PASTA_DE_AVALIACAO / "perguntas_rag_v2.json"
ARQUIVO_GUIA = PASTA_DE_ORIENTACAO / "guia_alimentar_populacao_brasileira_2ed.pdf"


def criar_gerador(configuracao: Configuracao):
    if configuracao.modelo_embeddings == "e5":
        from economia.receitas.infraestrutura.embeddings_e5 import GeradorE5

        return GeradorE5(dispositivo=configuracao.dispositivo_embeddings)
    from economia.receitas.infraestrutura.embeddings_ollama import GeradorOllama

    return GeradorOllama(url=configuracao.ollama_url)


def criar_repositorio(configuracao: Configuracao, amostra: int | None = None):
    from economia.receitas.infraestrutura.repositorio_qdrant import RepositorioQdrant

    return RepositorioQdrant.conectar(
        configuracao.qdrant_url, configuracao.colecao_da_amostra(amostra)
    )


def descrever_maquina() -> str:
    import os
    import platform

    return f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs lógicas"


def carregar_documentos():
    """Guia Alimentar e os PDFs do catálogo. Arquivo que falta é avisado e fica de fora."""
    from economia.receitas.infraestrutura.carregadores import (
        DOCUMENTOS_DE_ORIENTACAO,
        carregar_documento_de_orientacao,
        carregar_guia_alimentar,
    )

    documentos = [carregar_guia_alimentar(ARQUIVO_GUIA)]
    for especificacao in DOCUMENTOS_DE_ORIENTACAO:
        if (PASTA_DE_ORIENTACAO / especificacao.arquivo).is_file():
            documentos.append(
                carregar_documento_de_orientacao(PASTA_DE_ORIENTACAO, especificacao)
            )
        else:
            print(
                f"Aviso: {especificacao.arquivo} não encontrado, fica fora",
                file=sys.stderr,
            )
    return documentos


def carregar_trechos(
    quantidade_recipenlg: int,
    amostra_de_receitas: int | None,
    so_orientacao: bool = False,
):
    from economia.receitas.aplicacao.indexar_base import amostra_fixa, montar_trechos
    from economia.receitas.infraestrutura.carregadores import (
        carregar_afrodite,
        carregar_receitas_da_web,
        carregar_recipenlg,
    )
    from economia.receitas.infraestrutura.embeddings_e5 import contador_de_tokens_e5

    receitas = []
    if not so_orientacao:
        # as receitas da web aprovadas no PR de revisão (spec 179) entram junto
        receitas = (
            carregar_afrodite(ARQUIVO_AFRODITE)
            + carregar_recipenlg(ARQUIVO_RECIPENLG, quantidade=quantidade_recipenlg)
            + carregar_receitas_da_web()
        )
    documentos = carregar_documentos()
    trechos, descartadas = montar_trechos(
        receitas, documentos, contar=contador_de_tokens_e5()
    )
    if amostra_de_receitas is not None:
        trechos = amostra_fixa(trechos, amostra_de_receitas)
    return trechos, descartadas


def configuracao_com_modelo(modelo: str | None) -> Configuracao:
    configuracao = obter_configuracao()
    if modelo is None:
        return configuracao
    return configuracao.model_copy(update={"modelo_embeddings": modelo})


def comando_indexar(args: argparse.Namespace) -> None:
    from economia.receitas.aplicacao.indexar_base import indexar

    configuracao = configuracao_com_modelo(args.modelo)
    trechos, descartadas = carregar_trechos(
        args.quantidade_recipenlg, args.amostra, args.so_orientacao
    )
    print(f"{len(trechos)} trechos ({descartadas} receitas incompletas descartadas)")
    gerador = criar_gerador(configuracao)
    repositorio = criar_repositorio(configuracao, args.amostra)
    colecao = repositorio.colecao

    def progresso(feitos: int, total: int) -> None:
        print(
            f"\r{colecao}: {feitos}/{total}",
            end="",
            file=sys.stderr,
            flush=True,
        )

    resultado = indexar(
        trechos,
        gerador,
        repositorio,
        tamanho_do_lote=args.lote,
        recriar=args.recriar,
        ao_progredir=progresso,
        receitas_descartadas=descartadas,
    )
    print(file=sys.stderr)
    print(
        f"{resultado.trechos} trechos gravados em {colecao} "
        f"em {resultado.segundos:.0f} s ({repositorio.contar()} na coleção)"
    )
    if not args.so_orientacao:
        import json

        PASTA_DE_AVALIACAO.mkdir(parents=True, exist_ok=True)
        registro = {
            "colecao": colecao,
            "modelo": gerador.nome,
            "trechos": resultado.trechos,
            "segundos": round(resultado.segundos, 1),
            "trechos_por_segundo": round(resultado.trechos / resultado.segundos, 2),
            "maquina": descrever_maquina(),
        }
        (PASTA_DE_AVALIACAO / f"indexacao_{colecao}.json").write_text(
            json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


# A avaliação das respostas usa o LLM sem aleatoriedade, para que duas execuções sejam comparáveis.
TEMPERATURA_DA_AVALIACAO = 0.0
SEMENTE_DA_AVALIACAO = 42


PROMPT_SEM_BASE = "resposta_sem_base"
MODOS = ("rag", "puro")


def criar_llm(configuracao: Configuracao, deterministico: bool = False, ao_gerar=None):
    """LLM do Ollama com a configuração. Na avaliação, temperatura 0 e semente fixa."""
    from economia.compartilhado.infraestrutura.llm_ollama import ModeloOllama

    return ModeloOllama(
        url=configuracao.ollama_url,
        modelo=configuracao.ollama_modelo,
        contexto=configuracao.ollama_contexto,
        tempo_limite=configuracao.ollama_tempo_limite,
        saida_maxima=configuracao.ollama_saida_maxima,
        ao_gerar=ao_gerar,
        **(
            {
                "temperatura": TEMPERATURA_DA_AVALIACAO,
                "semente": SEMENTE_DA_AVALIACAO,
            }
            if deterministico
            else {}
        ),
    )


def criar_prompts(configuracao: Configuracao, langfuse=None):
    """Prompts do Langfuse (com a cópia local quando ele não responde)."""
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        criar_cliente,
    )
    from economia.compartilhado.infraestrutura.prompts_langfuse import (
        PromptsDoLangfuse,
    )

    return PromptsDoLangfuse(langfuse or criar_cliente(configuracao))


def criar_responder(
    configuracao: Configuracao,
    amostra: int | None = None,
    deterministico: bool = False,
    llm=None,
    repositorio=None,
    gerador=None,
    prompts=None,
):
    from economia.receitas.aplicacao.consultar_nutricao import (
        ConsultarInformacaoNutricional,
    )
    from economia.receitas.aplicacao.responder_pergunta import ResponderPergunta
    from economia.receitas.infraestrutura.catalogo_taco import CatalogoTaco

    prompts = prompts or criar_prompts(configuracao)
    return ResponderPergunta(
        gerador or criar_gerador(configuracao),
        repositorio or criar_repositorio(configuracao, amostra),
        llm or criar_llm(configuracao, deterministico),
        prompt_do_sistema=prompts.carregar(
            "miau-ricio", configuracao.prompt_de_resposta
        ),
        limiar=configuracao.limiar_similaridade,
        prompt_de_extracao=prompts.carregar("miau-ricio", "extrair_ingredientes"),
        ingredientes_basicos=configuracao.ingredientes_basicos,
        tolerancia=configuracao.tolerancia_empate,
        resposta_estruturada=configuracao.resposta_estruturada,
        pedido_de_citacao=prompts.carregar("miau-ricio", "pedido_de_citacao")
        if configuracao.segunda_tentativa_de_citacao
        else None,
        consulta_nutricional=ConsultarInformacaoNutricional(CatalogoTaco())
        if configuracao.consulta_nutricional_taco
        else None,
    )


def criar_fabrica_da_api(configuracao: Configuracao, langfuse=None):
    """Fábrica do responder da API.

    O modelo e5, o Qdrant e o LLM são criados uma vez; os prompts são lidos a cada pergunta
    (o SDK guarda em memória por 5 minutos), para que mover o rótulo `production` no
    Langfuse valha sem reiniciar a API. Com o Langfuse, a busca e o LLM são registrados.
    """
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        RegistroDeGeracoes,
    )
    from economia.receitas.infraestrutura.experimento_langfuse import (
        RepositorioObservado,
    )

    prompts = criar_prompts(configuracao, langfuse)
    registro = RegistroDeGeracoes(langfuse, prompts.prompts_lidos) if langfuse else None
    llm = criar_llm(configuracao, ao_gerar=registro)
    gerador = criar_gerador(configuracao)
    # um repositório por coleção (a da produção e a do canário, spec 179), com o mesmo e5,
    # o mesmo LLM e os mesmos prompts: o canário não carrega o modelo duas vezes
    repositorios: dict[str | None, object] = {}

    def repositorio_da(colecao: str | None):
        if colecao not in repositorios:
            repositorio = criar_repositorio(
                configuracao.model_copy(update={"colecao_de_receitas": colecao})
                if colecao
                else configuracao
            )
            if langfuse:
                repositorio = RepositorioObservado(repositorio, langfuse)
            repositorios[colecao] = repositorio
        return repositorios[colecao]

    def fabricar(colecao: str | None = None):
        return criar_responder(
            configuracao,
            llm=llm,
            repositorio=repositorio_da(colecao),
            gerador=gerador,
            prompts=prompts,
        )

    return fabricar


def criar_caso_de_avaliacao(
    configuracao: Configuracao,
    modo: str,
    llm,
    amostra: int | None = None,
    repositorio=None,
    gerador=None,
    prompts=None,
):
    """Caso de uso avaliado: o RAG completo ou o LLM puro, com o mesmo LLM."""
    prompts = prompts or criar_prompts(configuracao)
    if modo == "puro":
        from economia.receitas.aplicacao.responder_sem_base import ResponderSemBase

        return ResponderSemBase(llm, prompts.carregar("miau-ricio", PROMPT_SEM_BASE))
    return criar_responder(
        configuracao,
        amostra,
        llm=llm,
        repositorio=repositorio,
        gerador=gerador,
        prompts=prompts,
    )


def nome_do_run(
    configuracao: Configuracao, modo: str, sufixo: str | None = None
) -> str:
    """Nome da execução: modo, LLM, prompt e, no RAG, o modelo de embeddings.

    O Langfuse junta no mesmo run as execuções com o mesmo nome no mesmo dataset. O sufixo
    (ex.: a máquina e a data) separa uma nova rodada das anteriores.
    """
    if modo == "puro":
        nome = f"puro-{configuracao.ollama_modelo}-{PROMPT_SEM_BASE}"
    else:
        nome = (
            f"rag-{configuracao.ollama_modelo}-{configuracao.prompt_de_resposta}"
            f"-{configuracao.modelo_embeddings}"
        )
    return f"{nome}-{sufixo}" if sufixo else nome


def nome_do_dataset(arquivo: Path, avaliadas: int, total: int) -> str:
    """Um dataset por conjunto de perguntas; um piloto (subconjunto) tem o seu."""
    nome = f"miau-ricio-{arquivo.stem}"
    return nome if avaliadas == total else f"{nome}-{avaliadas}de{total}"


def descrever_llm(configuracao: Configuracao) -> dict:
    """Digest, quantização e tamanho do modelo no Ollama, para a execução ser reproduzível."""
    import ollama

    cliente = ollama.Client(host=configuracao.ollama_url)
    try:
        detalhes = cliente.show(configuracao.ollama_modelo)["details"]
        digest = next(
            (
                m["digest"]
                for m in cliente.list()["models"]
                if m["model"] == configuracao.ollama_modelo
            ),
            None,
        )
    # Ollama fora do ar ou modelo não baixado: a execução falha depois, na 1ª pergunta
    except (ConnectionError, ollama.ResponseError) as erro:
        return {"erro": str(erro)}
    return {
        "digest": digest,
        "quantizacao": detalhes["quantization_level"],
        "parametros": detalhes["parameter_size"],
        "familia": detalhes["family"],
    }


def comando_perguntar(args: argparse.Namespace) -> None:
    """Mostra a consulta, os trechos recuperados, a resposta e as fontes (demonstração)."""
    import time

    from economia.receitas.aplicacao.responder_pergunta import formatar_fonte

    configuracao = configuracao_com_modelo(args.modelo)
    caso = criar_responder(configuracao, args.amostra)
    colecao = configuracao.colecao_da_amostra(args.amostra)
    print(f"Pergunta: {args.pergunta}")
    print(f"Coleção: {colecao} | limiar: {configuracao.limiar_similaridade}")

    if args.trechos:
        print("\nTrechos recuperados (acima do limiar):")
        for n, recuperado in enumerate(caso.recuperar(args.pergunta), start=1):
            trecho = recuperado.trecho
            print(
                f"  {n}. [{recuperado.score:.3f}] {trecho.tipo.value}: {trecho.titulo}"
            )

    inicio = time.perf_counter()
    resposta = caso.responder(args.pergunta)
    if resposta.ingredientes_disponiveis:
        print(
            f"\nIngredientes da pergunta: {', '.join(resposta.ingredientes_disponiveis)}"
        )
    print(f"\nResposta ({time.perf_counter() - inicio:.0f} s):\n{resposta.texto}")
    if resposta.trechos:
        print("\nFontes:")
        for n, recuperado in enumerate(resposta.trechos, start=1):
            print(f"  [{n}] {formatar_fonte(recuperado)}")


def comando_comparar(args: argparse.Namespace) -> None:
    """Avalia cada modelo no conjunto de perguntas e grava o resultado em data/avaliacao/."""
    import json
    from dataclasses import asdict

    from economia.receitas.aplicacao.avaliacao import (
        avaliar,
        carregar_perguntas,
        por_categoria,
    )

    perguntas = carregar_perguntas(args.perguntas)
    resumos = []
    for modelo in args.modelos:
        configuracao = configuracao_com_modelo(modelo)
        repositorio = criar_repositorio(configuracao, args.amostra)
        if repositorio.contar() == 0:
            print(
                f"{repositorio.colecao}: coleção vazia; rode indexar --modelo {modelo} antes"
            )
            continue
        resumo = avaliar(perguntas, criar_gerador(configuracao), repositorio, k=args.k)
        indexacao = PASTA_DE_AVALIACAO / f"indexacao_{repositorio.colecao}.json"
        resumos.append(
            {
                "colecao": repositorio.colecao,
                "trechos_na_colecao": repositorio.contar(),
                "indexacao": json.loads(indexacao.read_text())
                if indexacao.is_file()
                else None,
                **asdict(resumo),
                "separacao": round(resumo.separacao, 4),
                "limiar_sugerido": resumo.limiar_sugerido,
                "por_categoria": por_categoria(resumo.resultados),
            }
        )

    print(f"\n{len(perguntas)} perguntas, top-{args.k} | {descrever_maquina()}\n")
    cabecalho = (
        f"{'coleção':<38} {'Recall@k':>8} {'MRR':>6} {'score c/':>8} {'score s/':>8} "
        f"{'separação':>9} {'limiar':>6} {'s/consulta':>10}"
    )
    print(cabecalho)
    for r in resumos:
        print(
            f"{r['colecao']:<38} {r['recall']:>8.2f} {r['mrr']:>6.2f} "
            f"{r['score_medio_com_resposta']:>8.3f} {r['score_medio_sem_resposta']:>8.3f} "
            f"{r['separacao']:>9.3f} {r['limiar_sugerido']:>6.3f} {r['latencia_media']:>10.3f}"
        )
    for r in resumos:
        erros = [
            p for p in r["resultados"] if p["tem_resposta"] and p["posicao"] is None
        ]
        if erros:
            print(f"\n{r['colecao']}: perguntas sem acerto no top-{args.k}:")
            for p in erros:
                print(f"  {p['id']} ({p['categoria']}): {' | '.join(p['titulos'][:3])}")

    for r in resumos:
        print(f"\n{r['colecao']}: por categoria")
        print(
            f"  {'categoria':<24} {'perguntas':>9} {'Recall@k':>8} {'MRR':>6} {'maior score':>11}"
        )
        for categoria, m in r["por_categoria"].items():
            recall = "—" if m["recall"] is None else f"{m['recall']:.2f}"
            mrr = "—" if m["mrr"] is None else f"{m['mrr']:.2f}"
            print(
                f"  {categoria:<24} {m['perguntas']:>9} {recall:>8} {mrr:>6} {m['maior_score']:>11.3f}"
            )

    sufixo = f"_amostra{args.amostra}" if args.amostra else ""
    saida = args.saida or PASTA_DE_AVALIACAO / f"resultados_v1{sufixo}.json"
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(
        json.dumps(
            {
                "maquina": descrever_maquina(),
                "data": _agora(),
                "perguntas": str(args.perguntas),
                "k": args.k,
                "modelos": resumos,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\nResultado gravado em {saida}")


def _agora() -> str:
    from datetime import datetime

    return datetime.now().isoformat(timespec="seconds")


def mostrar_e_gravar_respostas(
    dados: dict, resumo, run: str, saida: Path, url_do_run=None
) -> None:
    """Imprime as métricas da avaliação das respostas e grava o resultado em JSON."""
    import json

    def taxa(valor) -> str:
        return "—" if valor is None else f"{valor:.0%}"

    def numero(valor) -> str:
        return "—" if valor is None else f"{valor:.3f}"

    print(f"\n{resumo.perguntas} perguntas | {run}")
    for rotulo, chave in (
        ("Acurácia do comportamento", "acuracia"),
        ("Taxa de resposta", "taxa_de_resposta"),
        ("Recusa correta (RN11)", "recusa_correta"),
        ("Aviso de preço (RN04)", "aviso_de_preco"),
        ("Fonte esperada citada", "fonte_esperada"),
        ("Hit@5", "hit"),
    ):
        print(f"  {rotulo:<28} {taxa(dados[chave]):>6}")
    for rotulo, chave in (
        ("ROUGE-1 F1", "rouge_1"),
        ("ROUGE-L F1", "rouge_l"),
        ("Cosseno com a referência", "cosseno"),
    ):
        print(f"  {rotulo:<28} {numero(dados[chave]):>6}")
    print(
        f"  {'Latência média / máxima':<28} {resumo.latencia_media:5.1f} s / {resumo.latencia_maxima:.1f} s"
    )
    if resumo.falsas_recusas:
        print(f"  Falsas recusas: {', '.join(resumo.falsas_recusas)}")
    if resumo.respostas_indevidas:
        print(f"  Respostas indevidas: {', '.join(resumo.respostas_indevidas)}")

    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\nResultado gravado em {saida}")
    if url_do_run:
        print(f"Run no Langfuse: {url_do_run}")


def mostrar_progresso_da_resposta(n, total, r) -> None:
    marca = "ok " if r.acertou else "ERR"
    fonte = {True: "fonte ok", False: "fonte errada", None: ""}[r.fonte_esperada]
    rouge = "" if r.rouge_l is None else f"ROUGE-L {r.rouge_l:.2f}"
    print(
        f"[{n:>3}/{total}] {marca} {r.id:<5} esperado={r.esperado:<15} "
        f"obtido={r.obtido:<15} {r.segundos:6.1f} s {fonte} {rouge}",
        flush=True,
    )


def avaliar_respostas_pela_api(args, configuracao: Configuracao, perguntas) -> None:
    """Avaliação de ponta a ponta (spec 140): cada pergunta vai para a rota da API.

    As métricas são as mesmas da avaliação pela CLI. A configuração que vale é a da API (o
    LLM, os prompts e a coleção com que ela foi iniciada); o resultado grava o LLM informado
    em `--llm` (ou `OLLAMA_MODELO`), que o workflow passa igual para a API e para cá.
    Todas as perguntas vão na mesma sessão, para a coleta das notas do juiz.
    """
    import uuid
    from dataclasses import asdict

    from economia.receitas.aplicacao.avaliacao_respostas import avaliar_respostas
    from economia.receitas.infraestrutura.responder_pela_api import ResponderPelaApi

    sessao = args.sessao or str(uuid.uuid4())
    responder = ResponderPelaApi(args.api_url, sessao=sessao)
    run = f"api-{configuracao.ollama_modelo}" + (
        f"-{args.sufixo_run}" if args.sufixo_run else ""
    )
    execucao = {
        "modo": "rag",
        "caminho": "api",
        "api_url": responder.url,
        "sessao": sessao,
        "run": run,
        "maquina": descrever_maquina(),
        "data": _agora(),
        "perguntas_arquivo": str(args.perguntas),
        "colecao": configuracao.colecao,
        "modelo_embeddings": configuracao.modelo_embeddings,
        "modelo_llm": configuracao.ollama_modelo,
        "llm": descrever_llm(configuracao),
        "limiar": configuracao.limiar_similaridade,
        "prompt_de_resposta": configuracao.prompt_de_resposta,
        "resposta_estruturada": configuracao.resposta_estruturada,
        "segunda_tentativa_de_citacao": configuracao.segunda_tentativa_de_citacao,
    }
    print(
        f"Execução {run} pela API {responder.url} | {len(perguntas)} perguntas | sessão {sessao}",
        flush=True,
    )
    # o e5 local calcula só o cosseno com a referência; a busca é a da API
    resumo = avaliar_respostas(
        perguntas,
        responder.responder,
        ao_progredir=mostrar_progresso_da_resposta,
        gerador=criar_gerador(configuracao),
    )
    dados = {**execucao, "langfuse_run": None, **asdict(resumo)}
    mostrar_e_gravar_respostas(dados, resumo, run, args.saida)


def comando_avaliar_respostas(args: argparse.Namespace) -> None:
    """Roda o caso de uso (RAG ou LLM puro) em cada pergunta e grava o resultado.

    Com as chaves do Langfuse, a execução vira um run do dataset das perguntas, com a busca e
    as chamadas ao LLM registradas e as métricas como pontuações. Sem as chaves, nada é enviado.
    """
    from dataclasses import asdict
    from functools import partial

    from economia.receitas.aplicacao.avaliacao import carregar_perguntas
    from economia.receitas.aplicacao.avaliacao_respostas import (
        avaliar_pergunta,
        avaliar_respostas,
        resumir_respostas,
    )

    configuracao = configuracao_com_modelo(args.modelo)
    ajustes = {
        chave: valor
        for chave, valor in (
            ("prompt_de_resposta", args.prompt),
            ("resposta_estruturada", args.estruturada),
            ("segunda_tentativa_de_citacao", args.segunda_tentativa),
            ("ollama_modelo", args.llm),
        )
        if valor is not None
    }
    configuracao = configuracao.model_copy(update=ajustes)
    todas = carregar_perguntas(args.perguntas)
    perguntas = todas
    if args.categorias:
        perguntas = [p for p in perguntas if p.categoria in args.categorias]
    if args.limite:
        perguntas = perguntas[: args.limite]
    if args.api_url:
        avaliar_respostas_pela_api(args, configuracao, perguntas)
        return

    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        RegistroDeGeracoes,
        criar_cliente,
    )

    langfuse = criar_cliente(configuracao)
    prompts = criar_prompts(configuracao, langfuse)
    registro = RegistroDeGeracoes(langfuse, prompts.prompts_lidos) if langfuse else None
    llm = criar_llm(configuracao, deterministico=True, ao_gerar=registro)
    # o e5 calcula o cosseno nos dois modos; no RAG, é o mesmo gerador da busca
    gerador = criar_gerador(configuracao)
    repositorio = None
    if args.modo == "rag":
        repositorio = criar_repositorio(configuracao, args.amostra)
        if langfuse:
            from economia.receitas.infraestrutura.experimento_langfuse import (
                RepositorioObservado,
            )

            repositorio = RepositorioObservado(repositorio, langfuse)
    caso = criar_caso_de_avaliacao(
        configuracao, args.modo, llm, args.amostra, repositorio, gerador, prompts
    )
    colecao = (
        configuracao.colecao_da_amostra(args.amostra) if args.modo == "rag" else None
    )
    run = nome_do_run(configuracao, args.modo, args.sufixo_run)
    execucao = {
        "modo": args.modo,
        "run": run,
        "maquina": descrever_maquina(),
        "data": _agora(),
        "perguntas_arquivo": str(args.perguntas),
        "colecao": colecao,
        "modelo_embeddings": configuracao.modelo_embeddings,
        "modelo_llm": configuracao.ollama_modelo,
        "llm": descrever_llm(configuracao),
        "limiar": configuracao.limiar_similaridade if args.modo == "rag" else None,
        "prompt_de_resposta": configuracao.prompt_de_resposta
        if args.modo == "rag"
        else PROMPT_SEM_BASE,
        "resposta_estruturada": configuracao.resposta_estruturada
        if args.modo == "rag"
        else True,
        "segunda_tentativa_de_citacao": configuracao.segunda_tentativa_de_citacao
        if args.modo == "rag"
        else False,
        "temperatura": TEMPERATURA_DA_AVALIACAO,
        "semente": SEMENTE_DA_AVALIACAO,
        "contexto": configuracao.ollama_contexto,
        "saida_maxima": configuracao.ollama_saida_maxima,
        "raciocinio": False,
        # versão de cada prompt lida do Langfuse, para reproduzir a execução
        "versoes_dos_prompts": dict(prompts.versoes),
    }
    print(f"Execução {run} | {len(perguntas)} perguntas", flush=True)

    progresso = mostrar_progresso_da_resposta

    avaliar = partial(avaliar_pergunta, responder=caso.responder, gerador=gerador)
    url_do_run = None
    if langfuse:
        from economia.receitas.infraestrutura.experimento_langfuse import (
            rodar_experimento,
            sincronizar_dataset,
        )

        dataset = nome_do_dataset(args.perguntas, len(perguntas), len(todas))
        sincronizar_dataset(langfuse, dataset, perguntas)
        resultados, url_do_run = rodar_experimento(
            langfuse,
            dataset,
            run,
            perguntas,
            avaliar,
            metadata={k: v for k, v in execucao.items() if k != "llm"},
            ao_progredir=progresso,
        )
        langfuse.flush()
        resumo = resumir_respostas(resultados)
    else:
        resumo = avaliar_respostas(
            perguntas, caso.responder, ao_progredir=progresso, gerador=gerador
        )
    dados = {**execucao, "langfuse_run": url_do_run, **asdict(resumo)}
    mostrar_e_gravar_respostas(dados, resumo, run, args.saida, url_do_run)


def comando_criar_avaliadores(args: argparse.Namespace) -> None:
    """Cria ou atualiza os evaluators gerenciados (Gemini como juiz) e a regra de avaliação."""
    from langfuse.api.core.api_error import ApiError

    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        AMBIENTE_PONTA_A_PONTA,
        ApiDoLangfuse,
        SemConexaoDoGemini,
        criar_avaliacao_ponta_a_ponta,
        criar_avaliadores,
    )
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        criar_cliente,
    )

    configuracao = obter_configuracao()
    langfuse = criar_cliente(configuracao)
    if langfuse is None:
        raise SystemExit("Configure LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY no .env")
    try:
        if args.ponta_a_ponta:
            ids = criar_avaliacao_ponta_a_ponta(
                ApiDoLangfuse(langfuse.api),
                configuracao.langfuse_modelo_juiz,
                criar_prompts(configuracao, langfuse).carregar,
                provedor=configuracao.langfuse_provedor_juiz,
            )
        else:
            ids = criar_avaliadores(
                ApiDoLangfuse(langfuse.api),
                configuracao.langfuse_modelo_juiz,
                configuracao.langfuse_amostra_juiz,
                configuracao.langfuse_amostra_juiz_local,
                criar_prompts(configuracao, langfuse).carregar,
                provedor=configuracao.langfuse_provedor_juiz,
            )
    except SemConexaoDoGemini as erro:
        raise SystemExit(str(erro)) from erro
    except ApiError as erro:
        mensagem = getattr(erro.body, "message", erro.body)
        raise SystemExit(
            f"O Langfuse recusou ({erro.status_code}): {mensagem}"
        ) from erro
    for nome, id in ids.items():
        print(f"{nome:<40} {id}")
    if args.ponta_a_ponta:
        print(
            f"Juiz: {configuracao.langfuse_provedor_juiz or 'Gemini'} / "
            f"{configuracao.langfuse_modelo_juiz}, 100% das respostas no ambiente "
            f"{AMBIENTE_PONTA_A_PONTA}"
        )
        return
    print(
        f"Juiz: {configuracao.langfuse_provedor_juiz or 'Gemini'} / "
        f"{configuracao.langfuse_modelo_juiz}, amostra de "
        f"{configuracao.langfuse_amostra_juiz:.0%} na produção e "
        f"{configuracao.langfuse_amostra_juiz_local:.0%} no desenvolvimento (local)"
    )


def _respostas_com_fidelidade_baixa(configuracao, desde: str) -> list:
    """Respostas do Miau-ricio na produção com fidelidade abaixo de 0,7 desde a data."""
    from datetime import datetime

    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        OBSERVACAO_AVALIADA,
    )
    from economia.compartilhado.infraestrutura.notas_langfuse import (
        respostas_com_nota_baixa,
    )
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        criar_cliente,
    )
    from economia.conversa.aplicacao.avaliar_resposta import (
        LIMIAR_DE_FIDELIDADE,
        RespostaComNotaBaixa,
    )

    langfuse = criar_cliente(configuracao)
    if langfuse is None:
        print("Sem as chaves do Langfuse: a curadoria usa só as avaliações da pessoa.")
        return []
    baixas = respostas_com_nota_baixa(
        langfuse,
        "fidelidade",
        datetime.fromisoformat(desde),
        LIMIAR_DE_FIDELIDADE,
        OBSERVACAO_AVALIADA,
        "pergunta",
        ambiente="producao",
    )
    return [
        RespostaComNotaBaixa(b["trace_id"], b["pergunta"], b["nota"]) for b in baixas
    ]


REGISTRO_DAS_PROMOCOES = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "avaliacao"
    / "promocoes-de-prompt.jsonl"
)


def _avaliar_candidato(nome: str, rotulo: str, conjunto: str) -> bool:
    """Roda a avaliação da aprovação lendo o `rotulo` no lugar do `production` do prompt e
    aprova contra a linha de base (o mesmo caminho do workflow Avaliação)."""
    import json
    import os
    import subprocess
    import sys
    import tempfile

    raiz = Path(__file__).resolve().parents[3]
    pasta = Path(tempfile.mkdtemp(prefix="promover-prompt-"))
    ambiente = os.environ | {
        "AVALIACAO_PROMPTS_SOBREPOSTOS": json.dumps({nome: rotulo})
    }
    sufixo = f"promover-{nome.replace('/', '-')}-{rotulo}"
    subprocess.run(
        [str(raiz / "scripts" / "avaliar-para-aprovacao.sh"), str(pasta), sufixo],
        check=True,
        env=ambiente,
        cwd=raiz,
    )
    aprovacao = subprocess.run(
        [
            sys.executable,
            "-m",
            "economia.compartilhado.aprovacao_da_avaliacao",
            conjunto,
            str(pasta / f"{conjunto}.json"),
        ],
        check=False,
        cwd=raiz,
    )
    print(f"Resultados da avaliação em {pasta}")
    return aprovacao.returncode == 0


def _quem_promove() -> str:
    import getpass
    import subprocess

    nome = subprocess.run(
        ["git", "config", "user.name"], capture_output=True, text=True, check=False
    ).stdout.strip()
    return nome or getpass.getuser()


def comando_promover_prompt(args: argparse.Namespace) -> None:
    """Promove uma versão de prompt com contrato e avaliação, ou volta a anterior (E2)."""
    import json

    from economia.compartilhado.infraestrutura.contratos_dos_prompts import (
        trechos_que_faltam,
    )
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        criar_cliente,
    )
    from economia.compartilhado.infraestrutura.rotulos_langfuse import (
        RotulosDoLangfuse,
    )
    from economia.compartilhado.promocao_de_prompt import (
        PromocaoRecusada,
        PromoverPrompt,
    )

    langfuse = criar_cliente(obter_configuracao())
    if langfuse is None:
        raise SystemExit("Configure LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY no .env")
    registro = args.registro

    def registrar(promocao) -> None:
        registro.parent.mkdir(parents=True, exist_ok=True)
        with registro.open("a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(promocao.para_dict(), ensure_ascii=False) + "\n")

    caso = PromoverPrompt(
        RotulosDoLangfuse(langfuse),
        trechos_que_faltam,
        _avaliar_candidato,
        registrar,
        _quem_promove(),
    )
    try:
        if args.voltar:
            anteriores = (
                [
                    json.loads(linha)
                    for linha in registro.read_text().splitlines()
                    if linha
                ]
                if registro.is_file()
                else []
            )
            promocao = caso.voltar(args.nome, anteriores, args.para)
        else:
            if args.versao is None:
                raise SystemExit("Informe a versão a promover (ou use --voltar).")
            promocao = caso.promover(args.nome, args.versao, args.sem_avaliacao)
    except PromocaoRecusada as erro:
        raise SystemExit(str(erro)) from erro
    print(
        f"{promocao.nome}: v{promocao.de} → v{promocao.para} ({promocao.resultado}). "
        f"Registrado em {registro}."
    )
    if promocao.resultado == "reprovado":
        raise SystemExit(1)


def comando_curadoria(args: argparse.Namespace) -> None:
    """Pedidos de receita e candidatos ao conjunto de regressão, a partir das avaliações da
    pessoa e das respostas com fidelidade baixa no juiz do Langfuse (G4). Os dois arquivos
    passam por revisão humana antes de qualquer uso."""
    import json

    from economia.conversa.aplicacao.avaliar_resposta import (
        RespostaComNotaBaixa,
        curar,
    )
    from economia.conversa.infraestrutura.repositorios_postgres import (
        RepositorioDeAvaliacoesPostgres,
    )

    configuracao = obter_configuracao()
    repositorio = RepositorioDeAvaliacoesPostgres.criar(configuracao.database_url)
    notas_baixas: list[RespostaComNotaBaixa] = []
    if not args.sem_langfuse:
        notas_baixas = _respostas_com_fidelidade_baixa(configuracao, args.desde)
    resultado = curar(repositorio.listar(args.desde), notas_baixas)
    args.saida.mkdir(parents=True, exist_ok=True)
    for nome, dados in (
        ("pedidos-de-receita.json", resultado.pedidos_de_receita),
        ("candidatos-regressao.json", resultado.candidatos_regressao),
    ):
        (args.saida / nome).write_text(
            json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(
        f"{len(resultado.pedidos_de_receita)} pedidos de receita e "
        f"{len(resultado.candidatos_regressao)} candidatos à regressão em {args.saida}"
    )


def comando_promover_colecao(args: argparse.Namespace) -> None:
    """Passo manual da spec 179: a coleção (em geral a do canário) vira a da produção."""
    from economia.worker.esteira_de_receitas import promover_colecao

    resultado = promover_colecao(args.colecao)
    print(
        f"Produção: {resultado['anterior'] or 'coleção de sempre'} → {resultado['colecao']}"
    )
    if resultado.get("pr"):
        print(f"PR do ponteiro das receitas da web: {resultado['pr']}")


def comando_comparar_execucoes(args: argparse.Namespace) -> None:
    """Mostra a diferença de cada métrica entre duas execuções da avaliação."""
    import json

    from economia.receitas.aplicacao.comparacao_de_avaliacoes import (
        comparar_categorias,
        comparar_execucoes,
        formatar_delta,
        tipo_da_execucao,
    )

    antes = json.loads(args.antes.read_text(encoding="utf-8"))
    depois = json.loads(args.depois.read_text(encoding="utf-8"))

    def valor(v) -> str:
        return "—" if v is None else f"{v:.3f}"

    print(
        f"Comparação ({tipo_da_execucao(antes)}): {args.antes.name} → {args.depois.name}\n"
    )
    print(f"{'métrica':<26} {'antes':>8} {'depois':>8} {'diferença':>9}")
    for d in comparar_execucoes(antes, depois):
        print(
            f"{d.metrica:<26} {valor(d.antes):>8} {valor(d.depois):>8} {formatar_delta(d.delta):>9}"
        )
    print("\nPor categoria:")
    for categoria, diferencas in comparar_categorias(antes, depois).items():
        partes = [
            f"{d.metrica} {valor(d.antes)} → {valor(d.depois)} ({formatar_delta(d.delta)})"
            for d in diferencas
        ]
        print(f"  {categoria:<24} " + " | ".join(partes))


def contar_pontos(url: str, colecao: str) -> int | None:
    """Pontos da coleção do Qdrant, ou `None` se ela não existe."""
    from qdrant_client import QdrantClient

    cliente = QdrantClient(url=url, timeout=60)
    if not cliente.collection_exists(colecao):
        return None
    return cliente.count(colecao, exact=True).count


def comando_conferir_dados(args: argparse.Namespace) -> None:
    """Conferência dos dados das receitas (spec 140): o conjunto de perguntas e o índice."""
    import json

    from economia.compartilhado.conferencia import conferir_contagem, formatar, gravar
    from economia.receitas.aplicacao.conferencia_dos_dados import conferir_perguntas

    configuracao = obter_configuracao()
    dados = json.loads(args.perguntas.read_text(encoding="utf-8"))
    conferencia = conferir_perguntas(dados.get("perguntas", []))
    colecao = configuracao.colecao
    manifesto = PASTA_DE_AVALIACAO / f"indexacao_{colecao}.json"
    if manifesto.is_file():
        esperado = json.loads(manifesto.read_text(encoding="utf-8"))["trechos"]
        pontos = contar_pontos(configuracao.qdrant_url, colecao)
        conferencia = conferencia.juntar(conferir_contagem(colecao, pontos, esperado))
    else:
        conferencia.avisos.append(
            f"Sem o manifesto {manifesto}: a contagem da coleção {colecao} não foi conferida."
        )
    print(
        formatar(conferencia, f"Dados das receitas ({args.perguntas.name}, {colecao})")
    )
    gravar(conferencia, args.saida)
    if not conferencia.ok:
        raise SystemExit(1)


def comando_coletar_notas(args: argparse.Namespace) -> None:
    """Notas do juiz (fidelidade e relevância) da avaliação pela API (spec 140)."""
    import json

    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        AVALIADORES,
        OBSERVACAO_AVALIADA,
    )
    from economia.compartilhado.infraestrutura.notas_langfuse import (
        acrescentar_notas_ao_resultado,
        formatar_notas,
    )
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        criar_cliente,
    )
    from economia.receitas.aplicacao.avaliacao import carregar_perguntas

    langfuse = criar_cliente(obter_configuracao())
    if langfuse is None:
        raise SystemExit("Configure LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY no .env")
    dados = json.loads(args.resultado.read_text(encoding="utf-8"))
    avaliadas = {r["id"] for r in dados.get("resultados", [])}
    id_por_texto = {
        p.pergunta: p.id
        for p in carregar_perguntas(Path(dados["perguntas_arquivo"]))
        if p.id in avaliadas
    }
    notas = acrescentar_notas_ao_resultado(
        args.resultado,
        langfuse,
        OBSERVACAO_AVALIADA,
        "pergunta",
        id_por_texto,
        [a.nome for a in AVALIADORES],
        args.tempo_limite,
        args.intervalo,
    )
    print(formatar_notas(notas))
    print(f"\nNotas gravadas em {args.resultado} (campo juiz)")


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="economia.receitas.cli", description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)

    indexar_parser = comandos.add_parser(
        "indexar", help="indexa a base de conhecimento no Qdrant"
    )
    indexar_parser.add_argument(
        "--modelo", choices=["e5", "qwen3"], help="padrão: MODELO_EMBEDDINGS"
    )
    indexar_parser.add_argument(
        "--recriar", action="store_true", help="apaga a coleção antes"
    )
    indexar_parser.add_argument(
        "--lote", type=int, default=16, help="trechos por lote (padrão: 16)"
    )
    indexar_parser.add_argument("--quantidade-recipenlg", type=int, default=3000)
    indexar_parser.add_argument(
        "--amostra",
        type=int,
        help="indexa só N receitas (metade de cada fonte) e todos os trechos de orientação, "
        "numa coleção própria (ex.: base_conhecimento_e5_amostra400)",
    )
    indexar_parser.add_argument(
        "--so-orientacao",
        action="store_true",
        help="indexa só os textos de orientação (as receitas já gravadas ficam)",
    )
    indexar_parser.set_defaults(funcao=comando_indexar)

    perguntar_parser = comandos.add_parser(
        "perguntar", help="responde uma pergunta com os trechos e as fontes"
    )
    perguntar_parser.add_argument("pergunta")
    perguntar_parser.add_argument(
        "--modelo", choices=["e5", "qwen3"], help="padrão: MODELO_EMBEDDINGS"
    )
    perguntar_parser.add_argument(
        "--sem-trechos",
        dest="trechos",
        action="store_false",
        help="não mostra os trechos recuperados",
    )
    perguntar_parser.add_argument(
        "--amostra", type=int, help="usa a coleção da amostra (ex.: 400)"
    )
    perguntar_parser.set_defaults(funcao=comando_perguntar)

    comparar_parser = comandos.add_parser(
        "comparar", help="compara os modelos de embeddings no conjunto de avaliação"
    )
    comparar_parser.add_argument(
        "--modelos", nargs="+", choices=["e5", "qwen3"], default=["e5", "qwen3"]
    )
    comparar_parser.add_argument(
        "--amostra", type=int, help="usa as coleções da amostra (ex.: 400)"
    )
    comparar_parser.add_argument("--k", type=int, default=5)
    comparar_parser.add_argument("--perguntas", type=Path, default=ARQUIVO_DE_PERGUNTAS)
    comparar_parser.add_argument(
        "--saida",
        type=Path,
        help="arquivo do resultado (padrão: data/avaliacao/resultados_v1.json)",
    )
    comparar_parser.set_defaults(funcao=comando_comparar)

    respostas_parser = comandos.add_parser(
        "avaliar-respostas",
        help="roda o caso de uso completo em cada pergunta e confere o comportamento",
    )
    respostas_parser.add_argument("--saida", type=Path, required=True)
    respostas_parser.add_argument(
        "--modo",
        choices=MODOS,
        default="rag",
        help="rag (busca, limiar e fontes) ou puro (só o LLM, sem a base)",
    )
    respostas_parser.add_argument(
        "--llm", help="modelo do Ollama (padrão: OLLAMA_MODELO, ex.: gemma3:12b)"
    )
    respostas_parser.add_argument(
        "--perguntas", type=Path, default=ARQUIVO_DE_PERGUNTAS
    )
    respostas_parser.add_argument(
        "--modelo", choices=["e5", "qwen3"], help="padrão: MODELO_EMBEDDINGS"
    )
    respostas_parser.add_argument(
        "--amostra", type=int, help="usa a coleção da amostra"
    )
    respostas_parser.add_argument(
        "--categorias", nargs="+", help="avalia só estas categorias"
    )
    respostas_parser.add_argument("--limite", type=int, help="avalia só as N primeiras")
    respostas_parser.add_argument(
        "--sufixo-run",
        help="acrescenta ao nome do run no Langfuse (ex.: linux-20261118), para não juntar com runs anteriores",
    )
    respostas_parser.add_argument(
        "--prompt",
        help="prompt da resposta no Langfuse (padrão: PROMPT_DE_RESPOSTA; ex.: resposta_com_fontes@v2)",
    )
    respostas_parser.add_argument(
        "--estruturada",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="pede ao LLM um JSON com a resposta e os trechos usados",
    )
    respostas_parser.add_argument(
        "--segunda-tentativa",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="pede ao LLM que reescreva citando quando a resposta vier sem citação",
    )
    respostas_parser.add_argument(
        "--api-url",
        help="avalia pela API (ex.: http://127.0.0.1:8010), com as mesmas métricas (spec 140)",
    )
    respostas_parser.add_argument(
        "--sessao",
        help="UUID v4 da sessão no Langfuse (padrão: um novo por execução; só com --api-url)",
    )
    respostas_parser.set_defaults(funcao=comando_avaliar_respostas)

    execucoes_parser = comandos.add_parser(
        "comparar-execucoes", help="diferença entre duas execuções da avaliação"
    )
    execucoes_parser.add_argument("antes", type=Path)
    execucoes_parser.add_argument("depois", type=Path)
    execucoes_parser.set_defaults(funcao=comando_comparar_execucoes)

    conferir_parser = comandos.add_parser(
        "conferir-dados",
        help="confere o conjunto de perguntas e a contagem do índice (spec 140)",
    )
    conferir_parser.add_argument(
        "--perguntas", type=Path, default=PASTA_DE_AVALIACAO / "perguntas_rag_v3.json"
    )
    conferir_parser.add_argument(
        "--saida", type=Path, help="grava a conferência em JSON"
    )
    conferir_parser.set_defaults(funcao=comando_conferir_dados)

    avaliadores_parser = comandos.add_parser(
        "criar-avaliadores",
        help="cria ou atualiza os evaluators do Langfuse (Gemini como juiz)",
    )
    avaliadores_parser.add_argument(
        "--ponta-a-ponta",
        action="store_true",
        help="cria o juiz da avaliação pela API: fidelidade, relevância e veredito, com "
        "100%% das respostas no ambiente ponta_a_ponta (spec 140)",
    )
    avaliadores_parser.set_defaults(funcao=comando_criar_avaliadores)

    curadoria_parser = comandos.add_parser(
        "curadoria",
        help="pedidos de receita e candidatos à regressão a partir das avaliações da pessoa",
    )
    curadoria_parser.add_argument(
        "--desde", required=True, help="data inicial das avaliações (AAAA-MM-DD)"
    )
    curadoria_parser.add_argument(
        "--saida", type=Path, required=True, help="pasta dos dois arquivos JSON"
    )
    curadoria_parser.add_argument(
        "--sem-langfuse",
        action="store_true",
        help="não lê as notas de fidelidade do juiz no Langfuse",
    )
    curadoria_parser.set_defaults(funcao=comando_curadoria)

    promover_parser = comandos.add_parser(
        "promover-prompt",
        help="move o rótulo production de um prompt só depois do contrato e da avaliação (E2)",
    )
    promover_parser.add_argument(
        "nome", help="nome no Langfuse, ex.: miau-ricio/resposta_com_fontes"
    )
    promover_parser.add_argument(
        "versao", type=int, nargs="?", help="versão a promover"
    )
    promover_parser.add_argument(
        "--voltar",
        action="store_true",
        help="volta o production para a versão anterior, sem avaliação (runbook)",
    )
    promover_parser.add_argument(
        "--para", type=int, help="com --voltar: a versão de destino, em vez da anterior"
    )
    promover_parser.add_argument(
        "--sem-avaliacao",
        action="store_true",
        help="promove só com o contrato (para prompts sem avaliação, como os do juiz)",
    )
    promover_parser.add_argument(
        "--registro", type=Path, default=REGISTRO_DAS_PROMOCOES, help=argparse.SUPPRESS
    )
    promover_parser.set_defaults(funcao=comando_promover_prompt)

    notas_parser = comandos.add_parser(
        "coletar-notas-do-juiz",
        help="acrescenta ao resultado da avaliação pela API as notas do juiz (spec 140)",
    )
    notas_parser.add_argument("--resultado", type=Path, required=True)
    notas_parser.add_argument("--tempo-limite", type=float, default=900)
    notas_parser.add_argument("--intervalo", type=float, default=30)
    notas_parser.set_defaults(funcao=comando_coletar_notas)

    promover_colecao_parser = comandos.add_parser(
        "promover-colecao",
        help="aponta o alias da produção para a coleção (passo manual do canário, spec 179)",
    )
    promover_colecao_parser.add_argument(
        "colecao", help="ex.: base_conhecimento_e5_<hash>, a coleção do canário"
    )
    promover_colecao_parser.set_defaults(funcao=comando_promover_colecao)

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
