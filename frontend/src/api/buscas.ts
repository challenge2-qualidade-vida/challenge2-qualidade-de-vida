// Buscas de receitas na web depois do 👎 (RN26, spec 186), pelo cliente gerado.
import { api, exigir } from "./cliente";
import type { components } from "./esquema";
import { lerProblema } from "./problemas";

export type BuscaDeReceitas = components["schemas"]["BuscaDeReceitas"];

export const listarBuscas = (identificador: string) =>
  exigir(api.GET("/buscas-de-receitas", { params: { header: { "X-Identificador-Anonimo": identificador } } }));

export async function marcarBuscaVista(buscaId: string, identificador: string): Promise<void> {
  const { response } = await api.POST("/buscas-de-receitas/{busca_id}/vista", {
    params: { path: { busca_id: buscaId }, header: { "X-Identificador-Anonimo": identificador } },
  });
  if (!response.ok) throw await lerProblema(response);
}
