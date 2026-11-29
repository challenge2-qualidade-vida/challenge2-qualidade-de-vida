// Dados falsos das rotas POST /documentos e GET /documentos/{documento_id} (#92), para a demo da semana 5.
// Imitam a fila da #92: o POST devolve "encaminhado" e cada consulta avança uma etapa, até "extraido".
// Nota fictícia, escrita à mão, com valores em centavos. Não lê o arquivo: devolve sempre a
// mesma nota, com a resposta escolhida pela pergunta.
import type { components } from "../esquema";

type Esquemas = components["schemas"];

const TAMANHO_MAXIMO = 10 * 1024 * 1024;
const TIPOS: Record<string, "imagem" | "pdf"> = { "image/jpeg": "imagem", "image/png": "imagem", "application/pdf": "pdf" };

const ITENS: Esquemas["ItemDoDocumento"][] = [
  { descricao: "ARROZ T1 5KG", quantidade: 1, unidade: "UN", valor_total: 2490, confianca: 0.97, revisar: false },
  { descricao: "FEIJAO CARIOCA 1KG", quantidade: 2, unidade: "UN", valor_total: 1598, confianca: 0.95, revisar: false },
  { descricao: "BANANA PRATA KG", quantidade: 1.2, unidade: "KG", valor_total: 659, confianca: 0.78, revisar: true },
  { descricao: "TOMATE ITALIANO KG", quantidade: 0.8, unidade: "KG", valor_total: 512, confianca: 0.9, revisar: false },
  { descricao: "ALFACE CRESPA UN", quantidade: 1, unidade: "UN", valor_total: 299, confianca: 0.88, revisar: false },
];

const RESPOSTAS: [RegExp, string][] = [
  [/hortifr|fruta|verdura|legume/i, "Com hortifrúti foram R$ 14,70: banana, tomate e alface. Confira a banana: a leitura do peso ficou com baixa confiança."],
  [/caro|maior/i, "O item mais caro da nota é o arroz tipo 1 de 5 kg, por R$ 24,90."],
];
const RESPOSTA_PADRAO = "A nota tem 5 itens, com arroz, feijão e hortifrúti. Um item ficou marcado para você conferir.";

type Resultado = Esquemas["ResultadoDoDocumento"];

/** Documento já lido, como a consulta devolve no fim. */
export function documentoFalso(pergunta: string, tipo: "imagem" | "pdf", documentoId = `doc-falso-${Date.now()}`): Resultado {
  const resposta = RESPOSTAS.find(([padrao]) => padrao.test(pergunta))?.[1] ?? RESPOSTA_PADRAO;
  return { documento_id: documentoId, tipo, pergunta, status: "extraido", resposta, itens: ITENS, mensagem_erro: null };
}

const ENVIADOS = new Map<string, { pergunta: string; tipo: "imagem" | "pdf"; consultas: number }>();

/** Resposta do POST: documento encaminhado ao worker, ainda sem resposta. */
export function envioFalso(pergunta: string, tipo: "imagem" | "pdf"): Resultado {
  const documentoId = `doc-falso-${Date.now()}-${ENVIADOS.size}`;
  ENVIADOS.set(documentoId, { pergunta, tipo, consultas: 0 });
  return { documento_id: documentoId, tarefa_id: `tarefa-${documentoId}`, tipo, pergunta, status: "encaminhado", resposta: null, itens: null };
}

/** Resposta do GET: a primeira consulta vê "processando"; a segunda, o documento lido. Null se não existe. */
export function consultaFalsa(documentoId: string): Resultado | null {
  const enviado = ENVIADOS.get(documentoId);
  if (!enviado) return null;
  enviado.consultas += 1;
  if (enviado.consultas < 2) {
    return { documento_id: documentoId, tipo: enviado.tipo, pergunta: enviado.pergunta, status: "processando", resposta: null, itens: null, mensagem_erro: null };
  }
  return documentoFalso(enviado.pergunta, enviado.tipo, documentoId);
}

/** Mesmas recusas da #92, em Problem Details. Devolve o status e a mensagem, ou o tipo aceito. */
export function conferirEnvioFalso(pergunta: unknown, arquivo: unknown): { status: number; title: string; detail: string } | { tipo: "imagem" | "pdf" } {
  if (typeof pergunta !== "string" || !pergunta.trim()) return { status: 400, title: "Pergunta ausente", detail: "A pergunta é obrigatória." };
  if (!(arquivo instanceof Blob)) return { status: 400, title: "Arquivo ausente", detail: "O arquivo é obrigatório." };
  const tipo = TIPOS[arquivo.type];
  if (!tipo) return { status: 415, title: "Formato não suportado", detail: "Formato de arquivo não suportado. Envie JPG, JPEG, PNG ou PDF." };
  if (arquivo.size === 0) return { status: 422, title: "Arquivo vazio", detail: "O arquivo enviado está vazio." };
  if (arquivo.size > TAMANHO_MAXIMO) return { status: 413, title: "Arquivo grande demais", detail: "O arquivo excede o tamanho máximo permitido." };
  return { tipo };
}
