"""CLI da conversa: exclusão dos dados de uma pessoa (LGPD, art. 18; H1, spec 180).

    poetry run python -m economia.conversa.cli excluir-dados --identificador <uuid>
    poetry run python -m economia.conversa.cli excluir-dados --email <e-mail> --confirmar

Sem `--confirmar`, só mostra quantos registros seriam apagados em cada lugar. O passo a passo
do atendimento do pedido está em `docs/processo/exclusao-de-dados.md`.
"""

import argparse

from economia.compartilhado.configuracao import obter_configuracao


def _lugares(configuracao, sem_langfuse: bool) -> list:
    from sqlalchemy import create_engine

    from economia.conversa.infraestrutura.exclusao_postgres import lugares_da_conversa
    from economia.financas.infraestrutura.repositorio_gastos_postgres import (
        GastosDaPessoaPostgres,
    )

    engine = create_engine(configuracao.database_url, pool_pre_ping=True)
    lugares = [*lugares_da_conversa(engine), GastosDaPessoaPostgres(engine)]
    if sem_langfuse:
        return lugares
    from economia.compartilhado.infraestrutura.exclusao_langfuse import (
        TracesDaPessoaLangfuse,
    )
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        criar_cliente,
    )

    langfuse = criar_cliente(configuracao)
    if langfuse is None:
        raise SystemExit(
            "Sem as chaves do Langfuse: configure-as ou use --sem-langfuse (e apague os "
            "traces à mão, como diz docs/processo/exclusao-de-dados.md)."
        )
    return [*lugares, TracesDaPessoaLangfuse(langfuse)]


def _identificador_pelo_email(configuracao, email: str) -> str:
    from economia.conversa.dominio.conta import normalizar_email
    from economia.conversa.infraestrutura.repositorios_postgres import (
        RepositorioDeContasPostgres,
    )

    conta = RepositorioDeContasPostgres.criar_do_banco(
        configuracao.database_url
    ).por_email(normalizar_email(email))
    if conta is None:
        raise SystemExit("Nenhuma conta com esse e-mail.")
    return conta.identificador_anonimo


def comando_excluir_dados(args: argparse.Namespace) -> None:
    from economia.conversa.aplicacao.excluir_dados import (
        ExcluirDadosDaPessoa,
        IdentificadorInvalido,
    )

    configuracao = obter_configuracao()
    identificador = args.identificador or _identificador_pelo_email(
        configuracao, args.email
    )
    caso = ExcluirDadosDaPessoa(_lugares(configuracao, args.sem_langfuse))
    try:
        resultado = caso.executar(identificador, confirmar=args.confirmar)
    except IdentificadorInvalido as erro:
        raise SystemExit(str(erro)) from erro
    verbo = "Apagados" if resultado.apagado else "Seriam apagados"
    for lugar, quantos in resultado.registros.items():
        print(f"{lugar:<24} {quantos}")
    print(f"{verbo}: {resultado.total} registros.")
    if not resultado.apagado:
        print("Nada foi apagado. Confira e rode de novo com --confirmar.")


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="economia.conversa.cli")
    comandos = parser.add_subparsers(required=True)
    excluir = comandos.add_parser(
        "excluir-dados",
        help="apaga os dados de uma pessoa (conta, histórico, consentimento, "
        "avaliações, gastos e traces no Langfuse)",
    )
    quem = excluir.add_mutually_exclusive_group(required=True)
    quem.add_argument("--identificador", help="identificador anônimo (UUID v4)")
    quem.add_argument("--email", help="e-mail da conta; acha o identificador por ele")
    excluir.add_argument(
        "--confirmar", action="store_true", help="apaga de fato (sem ele, só conta)"
    )
    excluir.add_argument(
        "--sem-langfuse", action="store_true", help="não procura os traces no Langfuse"
    )
    excluir.set_defaults(funcao=comando_excluir_dados)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = criar_parser().parse_args(argv)
    args.funcao(args)


if __name__ == "__main__":
    main()
