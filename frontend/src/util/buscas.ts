// Textos e regras da busca de receitas na web depois do 👎 (RN26, spec 186). Funções puras.
import type { BuscaDeReceitas } from "../api/buscas";

/** De quanto em quanto tempo o app consulta as buscas da pessoa. */
export const INTERVALO_DAS_BUSCAS_MS = 30_000;
/** Evento da janela que a avaliação dispara ao abrir uma busca: o app consulta na hora. */
export const EVENTO_BUSCA_ABERTA = "economia:busca-aberta";

/** "banana, manga e melão" */
export function listaDeAlimentos(alimentos: string[]): string {
  if (alimentos.length <= 1) return alimentos.join("");
  return `${alimentos.slice(0, -1).join(", ")} e ${alimentos[alimentos.length - 1]}`;
}

/** O que a pessoa vê logo depois do 👎 que abriu a busca. */
export const textoDaBuscaAberta = (alimentos: string[]) =>
  `O Miau-ricio vai procurar receitas com ${listaDeAlimentos(alimentos)} na web. Você recebe um aviso aqui quando ele terminar.`;

/** Buscas que terminaram e a pessoa ainda não viu: viram aviso. */
export const buscasParaAvisar = (buscas: BuscaDeReceitas[]): BuscaDeReceitas[] =>
  buscas.filter((b) => b.situacao !== "buscando" && !b.vista);

/** O título do aviso de uma busca que terminou. */
export function tituloDoAviso(busca: BuscaDeReceitas): string {
  const alimentos = listaDeAlimentos(busca.alimentos);
  if (busca.situacao === "concluida") {
    const n = busca.receitas.length;
    return `🐾 O Miau-ricio achou ${n} receita${n > 1 ? "s" : ""} com ${alimentos}`;
  }
  return `🐾 O Miau-ricio não achou receitas com ${alimentos} na web`;
}
