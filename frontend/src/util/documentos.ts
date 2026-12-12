// Tela Documento (#95): checagens antes do envio, textos do processamento, a consulta do resultado
// e a revisão da nota lida (#93). A tela só evita um envio que a API recusaria. Quem valida de
// verdade é a API (#92), e quem decide o que vai para revisão também (RN09, `situacao` do item).
// A tela não calcula valores: só formata os centavos que a API manda (RN01).
import type { components } from "../api/esquema";
import { reais } from "./formato";

type Esquemas = components["schemas"];
export type ResultadoDoDocumento = Esquemas["ResultadoDoDocumento"];
export type StatusDoDocumento = Esquemas["StatusDoDocumento"];
export type ItemDaNota = Esquemas["ItemDaNota"];
export type NotaLida = Esquemas["NotaLida"];
export type MotivoDeRevisao = Esquemas["MotivoDeRevisao"];
export type CategoriaDaNota = Esquemas["CategoriaDaNota"];
export type GastoDoMes = Esquemas["GastoDoMes"];
export type AcaoNaRevisao = Esquemas["AcaoNaRevisao"];

/** Mesmo limite da #92. */
export const TAMANHO_MAXIMO_DO_ARQUIVO = 10 * 1024 * 1024;

/** Formatos da #92: a API confere a extensão e o MIME, e os dois precisam combinar. */
const MIME_POR_EXTENSAO: Record<string, string> = { jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", pdf: "application/pdf" };
const TIPO_POR_MIME: Record<string, "imagem" | "pdf"> = { "image/jpeg": "imagem", "image/png": "imagem", "application/pdf": "pdf" };

/**
 * O worker ainda não lê PDF (#94): até lá, a tela recusa o PDF com um aviso claro, em vez de deixar a
 * leitura falhar no fim. Volte para true quando a #94 entrar.
 */
export const PDF_DISPONIVEL = false;
export const AVISO_DO_PDF = "A leitura de PDF ainda não chegou. Envie uma foto da nota (JPEG ou PNG).";
const FORMATOS = PDF_DISPONIVEL ? "uma imagem (JPEG ou PNG) ou um PDF" : "uma imagem (JPEG ou PNG)";

/** Valor do atributo `accept` do campo de arquivo. */
export const ACEITA = [...Object.keys(TIPO_POR_MIME), ...Object.keys(MIME_POR_EXTENSAO).map((e) => `.${e}`)]
  .filter((formato) => PDF_DISPONIVEL || !formato.includes("pdf"))
  .join(",");

/** Aviso de formato comum à tela Recibo e ao anexo da Mia, ou null se o formato serve. */
export function problemaDoFormato(arquivo: ArquivoEscolhido, verbo: "Envie" | "Anexe"): string | null {
  const tipo = tipoDoArquivo(arquivo);
  if (!tipo) return `${verbo} ${FORMATOS}.`;
  if (tipo === "pdf" && !PDF_DISPONIVEL) return AVISO_DO_PDF;
  return null;
}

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
  if (!arquivo) return PDF_DISPONIVEL ? "Escolha uma imagem ou um PDF." : "Escolha a foto da nota.";
  const formato = problemaDoFormato(arquivo, "Envie");
  if (formato) return formato;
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
/**
 * Perguntas de exemplo da tela Recibo. O Recibaldo responde a dois tipos: receita com o que foi
 * comprado e o resumo da nota com o gasto do mês (resposta.py no backend).
 */
export const SUGESTOES_DO_RECIBO = [
  "O que posso cozinhar com isso?",
  "Que receita dá para fazer com essa compra?",
  "O que faço no jantar com isso e arroz?",
  "Quanto gastei nesta compra?",
  "Quanto já gastei este mês?",
];

export const PASSOS_DO_DOCUMENTO = [
  { figura: "passos/camera", titulo: "Envie o recibo", texto: "Foto da nota fiscal, reta e bem iluminada, até 10 MB." },
  { figura: "passos/pergunta", titulo: "Faça uma pergunta", texto: "Por exemplo: o que posso cozinhar com isso e arroz?" },
  { figura: "recibaldo", titulo: "O Recibaldo lê e responde", texto: "Ele lê os itens, marca com ⚠️ o que você deve conferir e chama o Miau-ricio para a receita." },
];

/** Etapas mostradas na tela, na ordem da #92. A última vale para qualquer fim de leitura. */
export const ETAPAS: { etapa: "recebido" | "validado" | "encaminhado" | "processando" | "lido"; texto: string }[] = [
  { etapa: "recebido", texto: "Documento recebido" },
  { etapa: "validado", texto: "Formato e tamanho conferidos" },
  { etapa: "encaminhado", texto: "Encaminhado para leitura" },
  { etapa: "processando", texto: "Lendo o documento" },
  { etapa: "lido", texto: "Leitura concluída" },
];

/** Status em que a leitura terminou com uma resposta. */
const LIDOS: StatusDoDocumento[] = ["concluido", "revisao_pendente", "foto_ilegivel"];

/** A leitura terminou com uma resposta (com ou sem pendências)? */
export const lido = (status: StatusDoDocumento) => LIDOS.includes(status);

/** Status em que a API não muda mais o documento sozinha (só pela revisão). */
export const terminou = (status: StatusDoDocumento) => lido(status) || status === "falhou";

/**
 * Etapas já alcançadas, na ordem. A tela só marca o que a API disse que aconteceu.
 * Em "falhou", a API não diz em que etapa parou: marca só até "encaminhado", que o POST confirmou.
 */
export function etapasAlcancadas(atual: StatusDoDocumento): string[] {
  const ate = atual === "falhou" ? "encaminhado" : lido(atual) ? "lido" : atual;
  const fim = ETAPAS.findIndex((e) => e.etapa === ate);
  return ETAPAS.slice(0, fim + 1).map((e) => e.etapa);
}

/**
 * Símbolo de cada etapa na tela. A foto ilegível chega ao fim da leitura, mas sem resposta útil:
 * a última etapa ganha ⚠️ em vez de ✅, para não parecer que deu tudo certo.
 */
export function simboloDaEtapa(etapa: string, atual: StatusDoDocumento): string {
  if (!etapasAlcancadas(atual).includes(etapa)) return "⏳";
  return etapa === "lido" && atual === "foto_ilegivel" ? "⚠️" : "✅";
}

export const MENSAGEM_DE_FALHA = "Não foi possível ler o documento. Tente de novo com outra foto ou outro PDF.";
export const MENSAGEM_DE_DEMORA = "A leitura está demorando mais que o normal. Tente de novo em alguns minutos.";
export const MENSAGEM_DE_REVISAO = "Confira os itens marcados com ⚠️ antes de usar estes valores.";

/** Aviso do processamento. Nunca diz que a leitura terminou antes de a API dizer. */
export function avisoDaEtapa(resultado: ResultadoDoDocumento): string | null {
  switch (resultado.status) {
    case "concluido": return null;
    case "revisao_pendente": return MENSAGEM_DE_REVISAO;
    case "foto_ilegivel": return resultado.resposta || MENSAGEM_DE_FALHA;
    case "falhou": return resultado.mensagem_erro || MENSAGEM_DE_FALHA;
    // A leitura de uma foto difícil leva cerca de um minuto (o worker tenta dois OCRs): o aviso diz isso
    // antes, para a pessoa não achar que travou (#96).
    case "processando": return "O Recibaldo está lendo o documento. Pode levar até um minuto, e a resposta aparece quando a leitura terminar.";
    case "encaminhado": return "O documento foi encaminhado para leitura. A resposta aparece quando a leitura terminar.";
    default: return "O documento foi recebido, mas a leitura ainda não começou.";
  }
}

/** O aviso é um problema (alerta) ou só informação? */
export const avisoEhAlerta = (status: StatusDoDocumento) => status === "falhou" || status === "foto_ilegivel";

/** Itens da nota que a tela mostra: os removidos na revisão somem. */
export const itensDaNota = (resultado: ResultadoDoDocumento): ItemDaNota[] =>
  (resultado.nota?.itens ?? []).filter((item) => item.situacao !== "removido");

export const precisaConferir = (item: ItemDaNota) => item.situacao === "a_confirmar";

/** "0.606" + "KG" → "0,606 KG". A quantidade vem em texto, sem conta nenhuma aqui. */
export function quantidade(item: Pick<ItemDaNota, "quantidade" | "unidade">): string {
  if (item.quantidade === null || item.quantidade === undefined || item.quantidade === "") return "—";
  let numero = item.quantidade.replace(".", ",");
  if (numero.includes(",")) numero = numero.replace(/0+$/, "").replace(/,$/, "");
  return item.unidade ? `${numero} ${item.unidade}` : numero;
}

const MOTIVOS: Record<MotivoDeRevisao, string> = {
  confianca_baixa: "leitura com pouca confiança",
  valor_incoerente: "quantidade × preço não bate com o valor",
  soma_nao_fecha: "a soma dos itens não bate com o total",
  leituras_divergentes: "as duas leituras deram valores diferentes",
  campo_nao_lido: "um campo não foi lido",
};

export const textoDoMotivo = (motivo: MotivoDeRevisao) => MOTIVOS[motivo] ?? motivo;

const CATEGORIAS: Record<CategoriaDaNota, string> = { mercado: "🛒 Mercado", farmacia: "💊 Farmácia", outro: "🧾 Outro" };
export const rotuloDaCategoria = (categoria: CategoriaDaNota) => CATEGORIAS[categoria] ?? categoria;

const NOMES_DA_CATEGORIA: Record<CategoriaDaNota, string> = { mercado: "mercado", farmacia: "farmácia", outro: "outras compras" };
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];

/** "2026-11" → "novembro de 2026". */
export function nomeDoMes(mes: string): string {
  const [ano, numero] = mes.split("-");
  const nome = MESES[Number(numero) - 1];
  return nome ? `${nome} de ${ano}` : mes;
}

/** Texto do cartão do gasto do mês. Os valores já vêm somados pela API (RN33). */
export function textoDoGasto(gasto: GastoDoMes): { titulo: string; detalhe: string } {
  const titulo = `Gasto com ${NOMES_DA_CATEGORIA[gasto.categoria] ?? gasto.categoria} em ${nomeDoMes(gasto.mes)}: ${reais(gasto.acumulado_centavos)}`;
  const detalhe = `Esta nota: ${reais(gasto.valor_da_nota_centavos)}.` + (gasto.mes_presumido ? " A data da nota não foi lida, então vale o mês do envio." : "");
  return { titulo, detalhe };
}

/** Itens que a API marcou como alimento e que a pessoa pode liberar para a receita (RN34). */
export const alimentosParaConfirmar = (resultado: ResultadoDoDocumento): ItemDaNota[] =>
  resultado.tipo_de_resposta === "confirmar_alimentos" ? itensDaNota(resultado).filter((i) => i.alimento) : [];

/**
 * "12,50", "12.5" ou "1.234,56" → centavos, sem passar por número com vírgula flutuante.
 * Devolve null quando o texto não é um valor em reais.
 */
export function centavosDoTexto(texto: string): number | null {
  const limpo = texto.trim().replace(/^R\$\s*/i, "");
  const m = /^(\d{1,3}(?:\.\d{3})*|\d+)(?:[.,](\d{1,2}))?$/.exec(limpo);
  if (!m) return null;
  const inteiro = m[1].replace(/\./g, "");
  // "12.5" com um ponto só e uma ou duas casas é decimal, não milhar
  const centavos = (m[2] ?? "").padEnd(2, "0");
  return Number(inteiro) * 100 + Number(centavos);
}

/** O que a pessoa decidiu para um item na tela. */
export type Decisao =
  | { acao: "confirmar"; alimento?: boolean }
  | { acao: "remover" }
  | { acao: "corrigir"; descricao: string; valor: string; alimento?: boolean };

/** O item é alimento depois do que a pessoa marcou na tela (spec 186)? */
export const alimentoNaTela = (item: ItemDaNota, decisao?: Decisao): boolean =>
  decisao && decisao.acao !== "remover" && decisao.alimento !== undefined ? decisao.alimento : !!item.alimento;

/**
 * A pessoa toca no 🍽️ de um item: marca ou desmarca como alimento. Sem outra decisão, a
 * marcação confirma o item; voltar à marcação da leitura desfaz a decisão.
 */
export function alternarAlimento(item: ItemDaNota, decisao?: Decisao): Decisao | null {
  const alimento = !alimentoNaTela(item, decisao);
  if (!decisao || decisao.acao === "remover") return alimento === !!item.alimento ? null : { acao: "confirmar", alimento };
  if (decisao.acao === "confirmar" && alimento === !!item.alimento) return null;
  return { ...decisao, alimento };
}

/** Decisões da tela → corpo do POST /revisao. Devolve o erro para a tela quando algo não vale. */
export function acoesDaRevisao(decisoes: Record<number, Decisao>): { acoes: AcaoNaRevisao[] } | { erro: string } {
  const acoes: AcaoNaRevisao[] = [];
  for (const [indice, decisao] of Object.entries(decisoes)) {
    const alimento = decisao.acao !== "remover" && decisao.alimento !== undefined ? { alimento: decisao.alimento } : {};
    if (decisao.acao !== "corrigir") {
      acoes.push({ indice: Number(indice), acao: decisao.acao, ...alimento });
      continue;
    }
    const descricao = decisao.descricao.trim();
    const valor = decisao.valor.trim() ? centavosDoTexto(decisao.valor) : undefined;
    if (valor === null) return { erro: `O valor "${decisao.valor}" não é um valor em reais.` };
    if (!descricao && valor === undefined) return { erro: "Preencha a descrição ou o valor do item corrigido." };
    acoes.push({
      indice: Number(indice), acao: "corrigir",
      ...(descricao ? { descricao } : {}),
      ...(valor !== undefined ? { valor_total_centavos: valor } : {}),
      ...alimento,
    });
  }
  if (!acoes.length) return { erro: "Marque o que fazer com pelo menos um item." };
  return { acoes };
}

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
 * Consulta o documento até a leitura terminar ou acabarem as tentativas. Com o OCR e o
 * Miau-ricio, a leitura leva até cerca de 90 s: 80 tentativas de 1,5 s dão 2 minutos.
 * Devolve o último estado e se a leitura terminou.
 */
export async function acompanharDocumento(
  inicial: ResultadoDoDocumento,
  { consultar, aoAtualizar, intervaloMs = 1500, tentativas = 80, esperar = (ms) => new Promise((r) => setTimeout(r, ms)), cancelado = () => false }: OpcoesDoAcompanhamento,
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
