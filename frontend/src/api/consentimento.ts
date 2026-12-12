// Termo de consentimento (H6) e avaliação da pessoa sobre as respostas (G3), pelo cliente gerado.
// Spec 180-feedback-e-llmops. O identificador anônimo vai em todas as chamadas (cliente.ts).
import { api, exigir } from "./cliente";
import type { components } from "./esquema";
import { lerProblema } from "./problemas";

export type TermoDeConsentimento = components["schemas"]["TermoDeConsentimento"];
export type SituacaoDoConsentimento = components["schemas"]["SituacaoDoConsentimento"];
export type MotivoDaAvaliacao = components["schemas"]["MotivoDaAvaliacao"];

export const MOTIVOS_DA_AVALIACAO: { valor: MotivoDaAvaliacao; texto: string }[] = [
  { valor: "nao_encontrou_receita", texto: "Não achei a receita que eu queria" },
  { valor: "resposta_errada", texto: "A resposta está errada" },
  { valor: "nao_respondeu", texto: "Não respondeu o que perguntei" },
  { valor: "outro", texto: "Outro motivo" },
];

export function lerTermo(): Promise<TermoDeConsentimento> {
  return exigir(api.GET("/termo-de-consentimento"));
}

export function consultarConsentimento(identificador: string): Promise<SituacaoDoConsentimento> {
  return exigir(api.GET("/consentimentos", { params: { header: { "X-Identificador-Anonimo": identificador } } }));
}

export async function aceitarTermo(identificador: string, versao: string): Promise<void> {
  const { response } = await api.POST("/consentimentos", {
    params: { header: { "X-Identificador-Anonimo": identificador } },
    body: { versao },
  });
  if (!response.ok) throw await lerProblema(response);
}

export async function revogarConsentimento(identificador: string): Promise<void> {
  const { response } = await api.DELETE("/consentimentos", { params: { header: { "X-Identificador-Anonimo": identificador } } });
  if (!response.ok) throw await lerProblema(response);
}

export async function avaliarResposta(
  idDaResposta: string,
  identificador: string,
  avaliacao: { util: boolean; motivo?: MotivoDaAvaliacao | null; comentario?: string | null },
): Promise<BuscaAberta | null> {
  const { data, response } = await api.POST("/respostas/{id_da_resposta}/avaliacao", {
    params: { path: { id_da_resposta: idDaResposta }, header: { "X-Identificador-Anonimo": identificador } },
    body: avaliacao,
  });
  if (!response.ok) throw await lerProblema(response);
  // o 👎 numa receita pode abrir uma busca de receitas na web (RN26, spec 186)
  return data?.busca_de_receitas ?? null;
}

export type BuscaAberta = components["schemas"]["BuscaAberta"];

