"""Contratos da camada de aplicação financeira."""

from typing import Protocol

from economia.financas.dominio.gastos import Gasto
from economia.financas.dominio.valores import MesDeReferencia


class RepositorioDeGastos(Protocol):
    """Contrato para persistência e consulta de gastos."""

    def registrar(self, gasto: Gasto) -> bool:
        """Registra um gasto por documento.

        A implementação deve garantir idempotência por documento_id:
        registrar novamente o mesmo documento não pode duplicar o gasto.
        Quando o documento já existe com valores diferentes (por exemplo,
        uma segunda revisão corrigiu o total), o gasto existente é atualizado
        em vez de duplicado. Retorna True quando o gasto foi registrado agora
        ou atualizado porque algum campo mudou, e False só quando o documento
        já estava registrado com os mesmos valores.
        """
        ...

    def buscar_por_documento(self, documento_id: str) -> Gasto | None:
        """Recupera um gasto pelo identificador único do documento."""
        ...

    def listar_por_pessoa_e_periodo(
        self,
        identificador_anonimo: str,
        mes_inicial: MesDeReferencia,
        mes_final: MesDeReferencia,
    ) -> tuple[Gasto, ...]:
        """Lista os gastos de uma pessoa em um intervalo inclusivo de meses."""
        ...
