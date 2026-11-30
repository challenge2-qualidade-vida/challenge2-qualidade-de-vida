"""Confere se os itens anotados explicam o total da nota.

Conta, só com inteiros (centavos):

    soma dos valores dos itens − descontos dos itens − desconto do documento + acréscimos
    = total da nota

É a mesma verificação `soma_nao_fecha` da spec 93, aplicada às anotações: uma anotação
que não fecha tem item, desconto ou total anotado errado (ou a foto está cortada).

Uso: .venv/bin/python conferencia.py
"""

from dataclasses import dataclass

from benchmark import carregar_amostra

TOLERANCIA_POR_ITEM = 1  # centavo, arredondamento de itens por peso


@dataclass
class Conferencia:
    soma_itens: int
    descontos_itens: int
    desconto_documento: int
    acrescimos: int
    total: int

    @property
    def calculado(self) -> int:
        return (
            self.soma_itens
            - self.descontos_itens
            - self.desconto_documento
            + self.acrescimos
        )

    @property
    def diferenca(self) -> int:
        return self.calculado - self.total


def conferir(anotacao: dict) -> Conferencia | None:
    """Devolve a conta da anotação, ou None quando não dá para conferir."""
    campos = anotacao["campos"]
    itens = anotacao["itens"]
    total = campos["valor_total_centavos"]
    if total is None or not itens:
        return None
    # a foto mostra só parte dos itens: a soma não tem como fechar
    if campos["qtd_itens"] is not None and campos["qtd_itens"] != len(itens):
        return None
    if any(i["valor_total_centavos"] is None for i in itens):
        return None
    return Conferencia(
        soma_itens=sum(i["valor_total_centavos"] for i in itens),
        descontos_itens=sum(i.get("desconto_centavos", 0) for i in itens),
        desconto_documento=campos.get("descontos_documento_centavos", 0),
        acrescimos=campos.get("acrescimos_centavos", 0),
        total=total,
    )


def fecha(anotacao: dict, conta: Conferencia) -> bool:
    return abs(conta.diferenca) <= TOLERANCIA_POR_ITEM * len(anotacao["itens"])


def main() -> None:
    for anotacao in carregar_amostra():
        conta = conferir(anotacao)
        if conta is None:
            print(
                f"{anotacao['id']}  —  sem como conferir (sem total ou itens incompletos)"
            )
            continue
        marca = "ok" if fecha(anotacao, conta) else "NÃO FECHA"
        print(
            f"{anotacao['id']}  {marca:9}  itens {conta.soma_itens} − desc. "
            f"{conta.descontos_itens + conta.desconto_documento} + acrésc. {conta.acrescimos}"
            f" = {conta.calculado}  | total {conta.total}  (dif. {conta.diferenca})"
        )


if __name__ == "__main__":
    main()
