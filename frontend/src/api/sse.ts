// Chat da Mia com resposta em SSE (spec sem-issue-chat-da-mia). A mensagem vai num POST com
// multipart (texto e, se houver, a foto do recibo), e o EventSource do navegador só faz GET,
// então o stream é lido com fetch. É a única chamada à API fora do cliente gerado, porque o
// openapi-fetch não lê streams; o caminho e os tipos vêm do mesmo contrato.
import { renovar, tokenAtual } from "../autenticacao/sessao";
import type { components, paths } from "./esquema";
import { lerProblema, ProblemaDaApi } from "./problemas";
import { transporte } from "./transporte";

export type BlocosDaMia = components["schemas"]["BlocosDaMia"];
export type AgenteDaMia = components["schemas"]["AgenteDaMia"];
export type IntencaoDaMia = components["schemas"]["IntencaoDaMia"];

export type EventoDaConversa =
  | { tipo: "agente"; agente: AgenteDaMia; intencao: IntencaoDaMia }
  | { tipo: "tarefa"; id: string }
  | { tipo: "texto"; texto: string }
  | { tipo: "blocos"; blocos: BlocosDaMia }
  | { tipo: "erro"; problema: ProblemaDaApi }
  | { tipo: "fim"; idDaResposta: string | null };

type CaminhoDasMensagens = keyof paths & "/conversas/{conversa_id}/mensagens";
const CAMINHO: CaminhoDasMensagens = "/conversas/{conversa_id}/mensagens";

/** Lê "event:" e "data:" do stream e entrega um evento por vez. */
export async function* lerEventos(resposta: Response): AsyncGenerator<EventoDaConversa> {
  if (!resposta.body) return;
  const leitor = resposta.body.pipeThrough(new TextDecoderStream()).getReader();
  let resto = "";
  for (;;) {
    const { value, done } = await leitor.read();
    if (done) break;
    resto += value;
    const partes = resto.split("\n\n");
    resto = partes.pop() ?? "";
    for (const parte of partes) {
      let nome = "message", dados = "";
      for (const linha of parte.split("\n")) {
        if (linha.startsWith("event:")) nome = linha.slice(6).trim();
        else if (linha.startsWith("data:")) dados += (dados ? "\n" : "") + linha.slice(5).replace(/^ /, "");
      }
      const valor = dados ? JSON.parse(dados) : null;
      if (nome === "agente") yield { tipo: "agente", agente: valor.agente, intencao: valor.intencao };
      else if (nome === "tarefa") yield { tipo: "tarefa", id: valor.id };
      else if (nome === "texto") yield { tipo: "texto", texto: valor };
      else if (nome === "blocos") yield { tipo: "blocos", blocos: valor };
      else if (nome === "erro") yield { tipo: "erro", problema: new ProblemaDaApi(valor) };
      else if (nome === "fim") yield { tipo: "fim", idDaResposta: valor?.id_da_resposta ?? null };
    }
  }
}

export interface Mensagem {
  texto: string;
  arquivo?: File | null;
  /** MIME do arquivo quando o navegador não informa (a API confere contra a extensão). */
  mime?: string | null;
  identificador?: string;
}

export async function enviarMensagem(conversa: string, mensagem: Mensagem, buscar: typeof fetch = transporte): Promise<AsyncGenerator<EventoDaConversa>> {
  const pedir = () => {
    const corpo = new FormData();
    corpo.append("texto", mensagem.texto);
    if (mensagem.arquivo) {
      const { arquivo } = mensagem;
      corpo.append("arquivo", arquivo.type ? arquivo : new File([arquivo], arquivo.name, { type: mensagem.mime ?? "" }));
    }
    return buscar(`/api/v1${CAMINHO.replace("{conversa_id}", encodeURIComponent(conversa))}`, {
      method: "POST",
      headers: {
        Accept: "text/event-stream",
        ...(tokenAtual() ? { Authorization: `Bearer ${tokenAtual()}` } : {}),
        ...(mensagem.identificador ? { "X-Identificador-Anonimo": mensagem.identificador } : {}),
      },
      body: corpo,
    });
  };
  let resposta = await pedir();
  if (resposta.status === 401 && (await renovar())) resposta = await pedir();
  if (!resposta.ok) throw await lerProblema(resposta);
  return lerEventos(resposta);
}
