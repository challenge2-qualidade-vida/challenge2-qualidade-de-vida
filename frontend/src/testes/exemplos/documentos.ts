// Dados falsos das rotas de documentos (#92, #93), para a demo da semana 5 sem o backend.
// Imitam a fila da #92: o POST devolve "encaminhado" e cada consulta avança uma etapa, até a nota
// lida com um item a conferir ("revisao_pendente"). A revisão falsa aplica as ações e devolve
// "concluido" com o gasto do mês. Nota fictícia, escrita à mão, com valores em centavos. Não lê o
// arquivo: devolve sempre a mesma nota, com a resposta escolhida pela pergunta.
import type { components } from "../../api/esquema";

type Esquemas = components["schemas"];
type Resultado = Esquemas["ResultadoDoDocumento"];
type Item = Esquemas["ItemDaNota"];

const TAMANHO_MAXIMO = 10 * 1024 * 1024;
const TIPOS: Record<string, "imagem" | "pdf"> = { "image/jpeg": "imagem", "image/png": "imagem", "application/pdf": "pdf" };

const item = (indice: number, descricao: string, quantidade: string, unidade: string, valor: number, confianca: number, conferir = false): Item => ({
  indice, descricao, quantidade, unidade, preco_unitario_centavos: null, valor_total_centavos: valor, desconto_centavos: 0, confianca,
  situacao: conferir ? "a_confirmar" : "confirmado", motivos: conferir ? ["confianca_baixa"] : [], alimento: true,
});

const ITENS: Item[] = [
  item(0, "ARROZ T1 5KG", "1", "UN", 2490, 0.97),
  item(1, "FEIJAO CARIOCA 1KG", "2", "UN", 1598, 0.95),
  item(2, "BANANA PRATA KG", "1.2", "KG", 659, 0.78, true),
  item(3, "TOMATE ITALIANO KG", "0.8", "KG", 512, 0.93),
  item(4, "ALFACE CRESPA UN", "1", "UN", 299, 0.92),
];

const NOTA: Esquemas["NotaLida"] = {
  cnpj_emitente: null, data_emissao: "2026-10-20", total_centavos: 5558, desconto_documento_centavos: 0,
  categoria: "mercado", motivos: [], mecanismo: "ocr", itens: ITENS,
};

const GASTO: Esquemas["GastoDoMes"] = { mes: "2026-10", categoria: "mercado", valor_da_nota_centavos: 5558, acumulado_centavos: 5558, mes_presumido: false };

const RESPOSTAS: [RegExp, string][] = [
  [/hortifr|fruta|verdura|legume/i, "Com hortifrúti foram R$ 14,70: banana, tomate e alface. Confira a banana: a leitura do peso ficou com baixa confiança."],
  [/caro|maior/i, "O item mais caro da nota é o arroz tipo 1 de 5 kg, por R$ 24,90."],
  [/receita|cozinhar|fazer com|preparar/i, "Com arroz, feijão, tomate e alface dá para fazer um arroz com feijão e salada de tomate (exemplo).\n\nFontes:\n- Receita de exemplo dos dados falsos"],
];
const RESPOSTA_PADRAO = "A nota tem 5 itens, com arroz, feijão e hortifrúti. Um item ficou marcado para você conferir.";

/** Documento já lido, como a consulta devolve no fim. */
export function documentoFalso(pergunta: string, tipo: "imagem" | "pdf", documentoId = `doc-falso-${Date.now()}`): Resultado {
  const resposta = RESPOSTAS.find(([padrao]) => padrao.test(pergunta))?.[1] ?? RESPOSTA_PADRAO;
  return {
    documento_id: documentoId, tipo, pergunta, status: "revisao_pendente", resposta,
    tipo_de_resposta: /receita|cozinhar|fazer com|preparar/i.test(pergunta) ? "receita" : "resumo",
    nota: structuredClone(NOTA), alimentos: ITENS.map((i) => i.descricao), gasto_do_mes: null, mensagem_erro: null,
  };
}

const ENVIADOS = new Map<string, { pergunta: string; tipo: "imagem" | "pdf"; consultas: number; lido?: Resultado }>();

/** Resposta do POST: documento encaminhado ao worker, ainda sem resposta. */
export function envioFalso(pergunta: string, tipo: "imagem" | "pdf"): Resultado {
  const documentoId = `doc-falso-${Date.now()}-${ENVIADOS.size}`;
  ENVIADOS.set(documentoId, { pergunta, tipo, consultas: 0 });
  return { documento_id: documentoId, tarefa_id: `tarefa-${documentoId}`, tipo, pergunta, status: "encaminhado", resposta: null, nota: null };
}

/** Resposta do GET: a primeira consulta vê "processando"; a segunda, o documento lido. Null se não existe. */
export function consultaFalsa(documentoId: string): Resultado | null {
  const enviado = ENVIADOS.get(documentoId);
  if (!enviado) return null;
  enviado.consultas += 1;
  if (enviado.consultas < 2) {
    return { documento_id: documentoId, tipo: enviado.tipo, pergunta: enviado.pergunta, status: "processando", resposta: null, nota: null, mensagem_erro: null };
  }
  enviado.lido ??= documentoFalso(enviado.pergunta, enviado.tipo, documentoId);
  return enviado.lido;
}

/** Resposta do POST /revisao: aplica as ações e fecha a nota. Devolve o erro como a API (404, 409, 400). */
export function revisaoFalsa(documentoId: string, revisao: Esquemas["RevisaoDaNota"]): Resultado | { status: number; title: string; detail: string } {
  const enviado = ENVIADOS.get(documentoId);
  if (!enviado) return { status: 404, title: "Documento não encontrado", detail: "Documento não encontrado ou expirado." };
  if (!enviado.lido?.nota) return { status: 409, title: "Sem nota", detail: "Este documento não tem uma nota lida para revisar." };
  const nota = structuredClone(enviado.lido.nota);
  for (const acao of revisao.itens) {
    const alvo = nota.itens.find((i) => i.indice === acao.indice);
    if (!alvo) return { status: 400, title: "Item inexistente", detail: `A nota não tem o item ${acao.indice}.` };
    alvo.motivos = [];
    alvo.situacao = acao.acao === "remover" ? "removido" : "confirmado";
    if (acao.acao === "corrigir") {
      if (acao.descricao) alvo.descricao = acao.descricao;
      if (acao.valor_total_centavos !== undefined) alvo.valor_total_centavos = acao.valor_total_centavos;
    }
  }
  const pendente = nota.itens.some((i) => i.situacao === "a_confirmar");
  enviado.lido = { ...enviado.lido, nota, status: pendente ? "revisao_pendente" : "concluido", gasto_do_mes: pendente ? null : GASTO };
  return enviado.lido;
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
