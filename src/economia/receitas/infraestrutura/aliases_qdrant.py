"""Aliases das coleções da base no Qdrant: produção e canário (spec 179, item C3).

A API lê a coleção pelo alias. Promover é apontar o alias para a coleção nova; voltar atrás
é apontá-lo de volta (ou removê-lo, no caso do canário). A troca é atômica no Qdrant.
"""

from typing import Any

from qdrant_client import models


class AliasesDoQdrant:
    def __init__(self, cliente: Any) -> None:
        self._cliente = cliente

    def colecao_do_alias(self, alias: str) -> str | None:
        for descricao in self._cliente.get_aliases().aliases:
            if descricao.alias_name == alias:
                return descricao.collection_name
        return None

    def apontar(self, alias: str, colecao: str) -> None:
        operacoes: list = []
        if self.colecao_do_alias(alias) is not None:
            operacoes.append(
                models.DeleteAliasOperation(
                    delete_alias=models.DeleteAlias(alias_name=alias)
                )
            )
        operacoes.append(
            models.CreateAliasOperation(
                create_alias=models.CreateAlias(
                    collection_name=colecao, alias_name=alias
                )
            )
        )
        self._cliente.update_collection_aliases(change_aliases_operations=operacoes)

    def remover(self, alias: str) -> None:
        if self.colecao_do_alias(alias) is None:
            return
        self._cliente.update_collection_aliases(
            change_aliases_operations=[
                models.DeleteAliasOperation(
                    delete_alias=models.DeleteAlias(alias_name=alias)
                )
            ]
        )
