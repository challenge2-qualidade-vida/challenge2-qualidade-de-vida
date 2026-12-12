"""Job do worker-retreino que busca receitas na web para uma pessoa (RN26, spec 186).

A API abre a busca depois do 👎 e põe este job na fila `retreino`. A busca e a extração são
as mesmas da esteira do retreino (#179); o resultado fica no banco, e o app avisa a pessoa.
"""

from functools import cache

from economia.compartilhado.configuracao import obter_configuracao


@cache
def _caso():
    from economia.receitas.aplicacao.busca_de_receitas import BuscarReceitas
    from economia.receitas.infraestrutura.buscas_postgres import (
        RepositorioDeBuscasPostgres,
    )
    from economia.receitas.infraestrutura.catalogo_taco import CatalogoTaco

    return BuscarReceitas(
        RepositorioDeBuscasPostgres.criar_do_banco(obter_configuracao().database_url),
        CatalogoTaco(),
    )


def buscar_receitas_para_a_pessoa(busca_id: str) -> dict:
    """Roda a busca e devolve o resumo, guardado pelo RQ (sem dados da pessoa)."""
    from economia.receitas.infraestrutura.paginas_da_web import BuscaNosSites
    from economia.worker.esteira_de_receitas import _LeitorDaWeb

    busca = _caso().executar(busca_id, BuscaNosSites(), _LeitorDaWeb())
    if busca is None:
        return {"busca": busca_id, "situacao": "inexistente"}
    return {
        "busca": busca_id,
        "situacao": busca.situacao.value,
        "receitas": len(busca.receitas),
    }
