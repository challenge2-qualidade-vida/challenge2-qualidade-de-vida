
"""Repositório Redis para persistência do estado de documentos."""

import json
from typing import ClassVar, cast

from redis import Redis

from economia.leitura_documentos.aplicacao.portas_documentos import (
    EstadoDocumento,
)


class RepositorioEstadoDocumentoRedis:
    """Persiste estados de documentos utilizando Redis."""

    STATUS_TERMINAIS: ClassVar[frozenset[str]] = frozenset(
        {"extraido", "falhou"}
    )

    def __init__(
        self,
        cliente: Redis,
        ttl_segundos: int = 86400,
        prefixo: str = "economia:documento:",
    ) -> None:
        if ttl_segundos <= 0:
            raise ValueError("O TTL deve ser maior que zero.")

        self._cliente = cliente
        self._ttl_segundos = ttl_segundos
        self._prefixo = prefixo

    def salvar(
        self,
        estado: EstadoDocumento,
        ttl_segundos: int | None = None,
    ) -> None:
        """Salva o estado sem expiração enquanto não for terminal."""

        chave = self._criar_chave(estado["documento_id"])
        conteudo = json.dumps(estado, ensure_ascii=False)

        self._cliente.set(chave, conteudo)

    def obter(self, documento_id: str) -> EstadoDocumento | None:
        """Recupera o estado atual do documento."""

        chave = self._criar_chave(documento_id)
        conteudo = self._cliente.get(chave)

        if conteudo is None:
            return None

        if isinstance(conteudo, bytes):
            conteudo = conteudo.decode("utf-8")

        estado = json.loads(conteudo)
        return cast(EstadoDocumento, estado)

    def atualizar(
        self,
        documento_id: str,
        atualizacoes: dict[str, object],
        ttl_segundos: int | None = None,
    ) -> None:
        """Atualiza o estado e aplica TTL quando atingir status terminal."""

        estado = self.obter(documento_id)

        if estado is None:
            raise KeyError(f"Documento não encontrado: {documento_id}")

        estado.update(atualizacoes)

        chave = self._criar_chave(documento_id)
        conteudo = json.dumps(estado, ensure_ascii=False)

        if estado["status"] in self.STATUS_TERMINAIS:
            ttl = (
                self._ttl_segundos
                if ttl_segundos is None
                else ttl_segundos
            )

            if ttl <= 0:
                raise ValueError("O TTL deve ser maior que zero.")

            self._cliente.set(chave, conteudo, ex=ttl)
        else:
            # SET sem EX remove eventual expiração anterior.
            self._cliente.set(chave, conteudo)

    def excluir(self, documento_id: str) -> None:
        """Remove o estado do documento."""

        self._cliente.delete(self._criar_chave(documento_id))

    def _criar_chave(self, documento_id: str) -> str:
        """Gera a chave Redis do documento."""

        return f"{self._prefixo}{documento_id}"
