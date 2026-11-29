// Tela Documento (#95): checagens antes do envio, textos do processamento e a consulta do resultado.
// A tela só evita um envio que a API recusaria. Quem valida de verdade é a API (#92), e quem
// decide o que vai para revisão também (RN09, campo `revisar`).
import type { components } from "../api/esquema";

type Esquemas = components["schemas"];
export type ResultadoDoDocumento = Esquemas["ResultadoDoDocumento"];
export type StatusDoDocumento = Esquemas["StatusDoDocumento"];
export type ItemDoDocumento = Esquemas["ItemDoDocumento"];

/** Mesmo limite da #92. */
export const TAMANHO_MAXIMO_DO_ARQUIVO = 10 * 1024 * 1024;

/** Formatos da #92: a API confere a extensão e o MIME, e os dois precisam combinar. */
const MIME_POR_EXTENSAO: Record<string, string> = { jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", pdf: "application/pdf" };
const TIPO_POR_MIME: Record<string, "imagem" | "pdf"> = { "image/jpeg": "imagem", "image/png": "imagem", "application/pdf": "pdf" };

/** Valor do atributo `accept` do campo de arquivo. */
export const ACEITA = [...Object.keys(TIPO_POR_MIME), ...Object.keys(MIME_POR_EXTENSAO).map((e) => `.${e}`)].join(",");

/** Só o que a tela precisa do arquivo: dá para testar sem um File de verdade. */
export interface ArquivoEscolhido { name: string; size: number; type: string }

const extensao = (nome: string) => (nome.includes(".") ? nome.split(".").pop()!.toLowerCase() : "");

/** MIME que vai no envio: o do navegador ou, sem ele, o da extensão (a API recusa MIME vazio). */
export function mimeDoArquivo(arquivo: ArquivoEscolhido): string | null {
  if (arquivo.type) return TIPO_POR_MIME[arquivo.type] ? arquivo.type : null;
  return MIME_POR_EXTENSAO[extensao(arquivo.name)] ?? null;
}

/** Imagem ou PDF, pelo tipo informado pelo navegador ou, sem ele, pela extensão. */
export function tipoDoArquivo(arquivo: ArquivoEscolhido): "imagem" | "pdf" | null {
  const mime = mimeDoArquivo(arquivo);
  return mime ? TIPO_POR_MIME[mime] : null;
}

/** Devolve o aviso para a tela, ou null se o envio pode ir para a API. */
export function problemaDoEnvio(pergunta: string, arquivo: ArquivoEscolhido | null): string | null {
  if (!pergunta.trim()) return "Escreva uma pergunta sobre o documento.";
  if (!arquivo) return "Escolha uma imagem ou um PDF.";
  if (!tipoDoArquivo(arquivo)) return "Envie uma imagem (JPEG ou PNG) ou um PDF.";
  if (arquivo.size === 0) return "O arquivo está vazio.";
  if (arquivo.size > TAMANHO_MAXIMO_DO_ARQUIVO) return "O arquivo pode ter até 10 MB.";
  return null;
}

/** Tamanho para mostrar ao lado do nome do arquivo. */
export function tamanhoDoArquivo(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} MB`;
}

/** Passos do "Como funciona" da tela. */
export const PASSOS_DO_DOCUMENTO = [
  { emoji: "📸", titulo: "Envie a nota", texto: "Foto do cupom do mercado ou o PDF da NFC-e, até 10 MB." },
  { emoji: "❓", titulo: "Faça uma pergunta", texto: "Por exemplo: quanto gastei com hortifrúti? Qual foi o item mais caro?" },
  { emoji: "🐱", titulo: "O Recibaldo lê e responde", texto: "Ele lista os itens da nota e marca com ⚠️ o que você deve conferir." },
];

/** Etapas mostradas na tela, na ordem da #92. O status "falhou" não é etapa: vira aviso. */
export const ETAPAS: { etapa: Exclude<StatusDoDocumento, "falhou">; texto: string }[] = [
  { etapa: "recebido", texto: "Documento recebido" },
  { etapa: "validado", texto: "Formato e tamanho conferidos" },
  { etapa: "encaminhado", texto: "Encaminhado para leitura" },
  { etapa: "processando", texto: "Lendo o documento" },
  { etapa: "extraido", texto: "Leitura concluída" },
];

/** Status em que a API não muda mais o documento. */
export const terminou = (status: StatusDoDocumento) => status === "extraido" || status === "falhou";

/**
 * Etapas já alcançadas, na ordem. A tela só marca o que a API disse que aconteceu.
 * Em "falhou", a API não diz em que etapa parou: marca só até "encaminhado", que o POST confirmou.
 */
export function etapasAlcancadas(atual: StatusDoDocumento): StatusDoDocumento[] {
  const ate = atual === "falhou" ? "encaminhado" : atual;
  const fim = ETAPAS.findIndex((e) => e.etapa === ate);
  return ETAPAS.slice(0, fim + 1).map((e) => e.etapa);
}

export const MENSAGEM_DE_FALHA = "Não foi possível ler o documento. Tente de novo com outra foto ou outro PDF.";
export const MENSAGEM_DE_DEMORA = "A leitura está demorando mais que o normal. Tente de novo em alguns minutos.";

/** Aviso enquanto a API não terminou a leitura ou quando ela falhou: nunca diz que a extração foi concluída. */
export function avisoDaEtapa(resultado: ResultadoDoDocumento): string | null {
  switch (resultado.status) {
    case "extraido": return null;
    case "falhou": return resultado.mensagem_erro || MENSAGEM_DE_FALHA;
    case "processando": return "O Recibaldo está lendo o documento. A resposta aparece quando a leitura terminar.";
    case "encaminhado": return "O documento foi encaminhado para leitura. A resposta aparece quando a leitura terminar.";
    default: return "O documento foi recebido, mas a leitura ainda não começou.";
  }
}

export const quantidade = (item: ItemDoDocumento) => {
  if (item.quantidade === null) return "—";
  const numero = item.quantidade.toLocaleString("pt-BR", { maximumFractionDigits: 3 });
  return item.unidade ? `${numero} ${item.unidade}` : numero;
};

export interface OpcoesDoAcompanhamento {
  /** Busca o estado atual (GET /documentos/{documento_id}). */
  consultar: (documentoId: string) => Promise<ResultadoDoDocumento>;
  /** Recebe cada estado novo, para a tela se atualizar. */
  aoAtualizar: (resultado: ResultadoDoDocumento) => void;
  intervaloMs?: number;
  tentativas?: number;
  esperar?: (ms: number) => Promise<void>;
  /** Para de consultar quando devolve true (a pessoa saiu ou enviou outro documento). */
  cancelado?: () => boolean;
}

/**
 * Consulta o documento até a leitura terminar ("extraido" ou "falhou") ou acabarem as tentativas.
 * Devolve o último estado e se a leitura terminou.
 */
export async function acompanharDocumento(
  inicial: ResultadoDoDocumento,
  { consultar, aoAtualizar, intervaloMs = 1500, tentativas = 40, esperar = (ms) => new Promise((r) => setTimeout(r, ms)), cancelado = () => false }: OpcoesDoAcompanhamento,
): Promise<{ resultado: ResultadoDoDocumento; terminou: boolean }> {
  let resultado = inicial;
  for (let i = 0; i < tentativas && !terminou(resultado.status); i++) {
    await esperar(intervaloMs);
    if (cancelado()) break;
    resultado = await consultar(resultado.documento_id);
    if (cancelado()) break;
    aoAtualizar(resultado);
  }
  return { resultado, terminou: terminou(resultado.status) };
}
