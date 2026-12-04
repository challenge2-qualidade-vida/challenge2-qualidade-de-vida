"""Entidades e agregados de gastos do contexto financeiro."""

from dataclasses import dataclass

from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)


@dataclass(frozen=True)
class Gasto:
    """Gasto registrado a partir de um documento revisado."""

    documento_id: str
    identificador_anonimo: str
    mes: MesDeReferencia
    categoria: CategoriaDeGasto
    valor: Dinheiro
    mes_presumido: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.documento_id, str):
            raise TypeError("O identificador do documento precisa ser uma string")
        if not self.documento_id.strip():
            raise ValueError("O documento precisa ter um identificador")

        if not isinstance(self.identificador_anonimo, str):
            raise TypeError("O identificador anônimo precisa ser uma string")
        if not self.identificador_anonimo.strip():
            raise ValueError(
                "O gasto precisa estar associado a um identificador anônimo"
            )

        if not isinstance(self.mes, MesDeReferencia):
            raise TypeError("O mês precisa ser um MesDeReferencia")

        if not isinstance(self.categoria, CategoriaDeGasto):
            raise TypeError("A categoria do gasto é inválida")

        if not isinstance(self.valor, Dinheiro):
            raise TypeError("O valor precisa ser um objeto Dinheiro")

        if not isinstance(self.mes_presumido, bool):
            raise TypeError("mes_presumido precisa ser booleano")


@dataclass(frozen=True)
class GastoDoMes:
    """Agregado dos gastos de uma pessoa em um mês de referência."""

    identificador_anonimo: str
    mes: MesDeReferencia
    gastos: tuple[Gasto, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.identificador_anonimo, str):
            raise TypeError("O identificador anônimo precisa ser uma string")
        if not self.identificador_anonimo.strip():
            raise ValueError("O agregado precisa de um identificador anônimo")

        if not isinstance(self.mes, MesDeReferencia):
            raise TypeError("O mês precisa ser um MesDeReferencia")

        if not isinstance(self.gastos, tuple):
            raise TypeError("Os gastos precisam ser informados como uma tupla")

        for gasto in self.gastos:
            if not isinstance(gasto, Gasto):
                raise TypeError("O agregado só pode conter objetos Gasto")

            if gasto.identificador_anonimo != self.identificador_anonimo:
                raise ValueError("Não é permitido misturar pessoas no agregado")

            if gasto.mes != self.mes:
                raise ValueError("Não é permitido misturar meses no agregado")

    @property
    def total(self) -> Dinheiro:
        total_centavos = sum(gasto.valor.centavos for gasto in self.gastos)
        return Dinheiro(total_centavos)

    @property
    def por_categoria(self) -> dict[CategoriaDeGasto, Dinheiro]:
        totais: dict[CategoriaDeGasto, int] = {}

        for gasto in self.gastos:
            categoria = gasto.categoria
            totais[categoria] = totais.get(categoria, 0) + gasto.valor.centavos

        return {categoria: Dinheiro(centavos) for categoria, centavos in totais.items()}

    @property
    def quantidade_documentos(self) -> int:
        return len(self.gastos)

    @property
    def quantidade_meses_presumidos(self) -> int:
        return sum(gasto.mes_presumido for gasto in self.gastos)
