// "Baixar receita" (fase 2b): monta um arquivo de texto com a pergunta, a resposta, os ingredientes
// que faltam e as fontes (RN10), a partir do que a API já mandou. Nada é calculado aqui (RN01).
import type { components } from "../api/esquema";

type RespostaDaPergunta = components["schemas"]["RespostaDaPergunta"];

/** Só respostas que encontraram algo na base têm receita para baixar. */
export const temReceita = (resposta: RespostaDaPergunta | null | undefined): resposta is RespostaDaPergunta =>
  !!resposta && resposta.encontrou && resposta.fontes.length > 0;

export function receitaEmTexto(pergunta: string, resposta: RespostaDaPergunta, data = new Date()): string {
  const linhas = [
    "EconoMIA · receita do Miau-ricio",
    `Salva em ${data.toLocaleDateString("pt-BR")}`,
    "",
    `Pergunta: ${pergunta}`,
    "",
    resposta.texto,
  ];
  const faltando = resposta.faltando.filter((f) => f.ingredientes.length > 0);
  if (faltando.length) {
    linhas.push("", "Ingredientes que faltam:");
    for (const f of faltando) linhas.push(`- ${f.receita}: ${f.ingredientes.join(", ")}`);
  }
  linhas.push("", "Fontes:");
  for (const f of resposta.fontes) linhas.push(`[${f.numero}] ${f.descricao}${f.url ? ` (${f.url})` : ""}`);
  linhas.push("", "Orientação para alimentação equilibrada da população geral; não substitui nutricionista.");
  return linhas.join("\n") + "\n";
}

/** Nome do arquivo a partir da primeira fonte de receita (ou da pergunta), sem acento nem símbolo. */
export function nomeDoArquivo(pergunta: string, resposta: RespostaDaPergunta): string {
  const base = resposta.fontes.find((f) => f.tipo === "receita")?.titulo ?? pergunta;
  const limpo = base.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60);
  return `receita-${limpo || "economia"}.txt`;
}

/** Entrega o texto como arquivo para a pessoa salvar. */
export function baixarArquivo(nome: string, texto: string): void {
  const url = URL.createObjectURL(new Blob([texto], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = nome;
  link.click();
  URL.revokeObjectURL(url);
}
