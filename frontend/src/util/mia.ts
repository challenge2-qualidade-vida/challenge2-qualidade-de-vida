// Chat da Mia (spec sem-issue-chat-da-mia): como cada evento do SSE muda a resposta na tela.
// Funções puras, testadas sem navegador.
import type { AgenteDaMia, BlocosDaMia, EventoDaConversa, IntencaoDaMia } from "../api/sse";
import { mensagemDoProblema } from "../api/problemas";
import { problemaDoFormato, TAMANHO_MAXIMO_DO_ARQUIVO, type ArquivoEscolhido } from "./documentos";

export interface RespostaDaMia {
  agente: AgenteDaMia | null;
  intencao: IntencaoDaMia | null;
  textos: string[];
  /** O Recibaldo está lendo a foto (evento "tarefa" até os blocos). */
  lendo: boolean;
  documentoId: string | null;
  blocos: BlocosDaMia | null;
  erro: string | null;
  terminou: boolean;
  /** Para a pessoa avaliar a resposta (G3); vem no evento "fim". */
  idDaResposta: string | null;
}

export const RESPOSTA_INICIAL: RespostaDaMia = {
  agente: null, intencao: null, textos: [], lendo: false, documentoId: null, blocos: null, erro: null, terminou: false, idDaResposta: null,
};

export function aplicarEvento(resposta: RespostaDaMia, evento: EventoDaConversa): RespostaDaMia {
  switch (evento.tipo) {
    case "agente": return { ...resposta, agente: evento.agente, intencao: evento.intencao };
    case "tarefa": return { ...resposta, lendo: true, documentoId: evento.id };
    case "texto": return { ...resposta, textos: [...resposta.textos, evento.texto] };
    case "blocos": return { ...resposta, blocos: evento.blocos, lendo: false };
    case "erro": return { ...resposta, erro: mensagemDoProblema(evento.problema), lendo: false };
    case "fim": return { ...resposta, lendo: false, terminou: true, idDaResposta: evento.idDaResposta };
  }
}

export const NOMES_DOS_AGENTES: Record<AgenteDaMia, string> = {
  mia: "a Mia", miauricio: "o Miau-ricio", recibaldo: "o Recibaldo", cifrao: "o Cifrão",
};

/** Foto do gato que responde (a Mia enquanto ainda não escolheu). */
export const fotoDoAgente = (agente: AgenteDaMia | null) => `img/${agente ?? "mia"}.webp`;

/** O que a tela diz enquanto a resposta não chegou. */
export function situacaoDaResposta(resposta: RespostaDaMia): string | null {
  if (resposta.terminou || resposta.erro || resposta.textos.length) return null;
  if (resposta.lendo) return "O Recibaldo está lendo o seu recibo… (pode levar até um minuto)";
  if (resposta.agente && resposta.agente !== "mia") return `A Mia chamou ${NOMES_DOS_AGENTES[resposta.agente]}. Esperando a resposta…`;
  if (resposta.agente === "mia") return "A Mia está verificando a alegação com as evidências…";
  return "A Mia está entendendo o pedido…";
}

/** O aviso da conferência só aparece à parte quando o cartão do recibo ou do veredito não o mostra. */
export const avisoParaMostrar = (blocos: BlocosDaMia | null) => (blocos?.documento || blocos?.veredito ? null : blocos?.aviso ?? null);

/** Usa o texto do Miau-ricio com as citações ligadas quando a Mia aprovou a resposta. */
export const mostrarReceitasComFontes = (blocos: BlocosDaMia | null) => Boolean(blocos?.receitas && !blocos.aviso);

/** Aviso para o anexo, antes de enviar. A API valida de novo. */
export function problemaDoAnexo(arquivo: ArquivoEscolhido | null): string | null {
  if (!arquivo) return null;
  const formato = problemaDoFormato(arquivo, "Anexe");
  if (formato) return formato;
  if (arquivo.size === 0) return "O arquivo está vazio.";
  if (arquivo.size > TAMANHO_MAXIMO_DO_ARQUIVO) return "O arquivo pode ter até 10 MB.";
  return null;
}

/** O que um arraste carrega: os tipos (durante o arraste) e os arquivos (ao soltar). */
export interface ArrasteDeArquivos { types: ArrayLike<string> | readonly string[]; files?: ArrayLike<File> | null }

/** Durante o arraste o navegador só mostra os tipos: "Files" quando vem um arquivo do aparelho. */
export const arrastaArquivo = (arraste: ArrasteDeArquivos | null): boolean =>
  !!arraste && Array.from(arraste.types).includes("Files");

/** O arquivo solto na conversa: com mais de um, vale o primeiro (spec 180, fase 2c). */
export const arquivoSolto = (arraste: ArrasteDeArquivos | null): File | null =>
  arraste?.files && arraste.files.length > 0 ? arraste.files[0] : null;

export const MENSAGEM_DO_ARRASTE = "📎 Solte a foto do recibo para anexar";

/** "Como funciona" da tela Mia (#144), no mesmo formato das telas Recibo e Verificar. */
export const PASSOS_DA_MIA = [
  { figura: "passos/conversa", titulo: "Escreva ou mande a foto", texto: "Pergunte sobre receitas e alimentação, ou toque no 📎 para anexar a foto de um recibo." },
  { figura: "mia", titulo: "A Mia chama o gato certo", texto: "O Recibaldo lê o recibo, o Miau-ricio sugere receitas e, num \"é verdade que…?\", ela mesma verifica com as evidências." },
  { figura: "passos/conferido", titulo: "Ela confere antes de responder", texto: "A resposta vem com as fontes. Sem fonte, ela avisa que não encontrou, em vez de inventar." },
];

export const SUGESTOES_DA_MIA = [
  "O que fazer com banana muito madura?",
  "É verdade que ovo aumenta o colesterol?",
  "Que receita posso fazer com o que comprei?",
  "Como guardar folhas verdes na geladeira?",
];
