// Receita sugerida pelo Miau-ricio (spec 24, item 4): o texto da base separado em ingredientes e
// modo de preparo, e cada ingrediente marcado como "tem" ou "falta". Quem conta o que falta é a
// API (RN01); a tela só cruza a lista dela com as linhas do texto.
import type { components } from "../api/esquema";

export type SugestaoDeReceita = components["schemas"]["SugestaoDeReceita"];

export interface SecoesDaReceita {
  ingredientes: string[];
  preparo: string;
}

const tirarMarcador = (linha: string) => linha.replace(/^\s*[-*•]\s*/, "").trim();

/** Um item por ingrediente: a base às vezes junta a lista numa linha, com ";" ou "•". */
export function separarIngredientes(linhas: string[]): string[] {
  return linhas.flatMap((l) => tirarMarcador(l).split(/[;•]/)).map((p) => p.trim().replace(/\.$/, "")).filter(Boolean);
}

/** "Ingredientes:\n- …\n\nModo de preparo:\n…" → listas para a tela. Sem as seções, tudo vira preparo. */
export function secoesDaReceita(texto: string): SecoesDaReceita {
  const linhas = texto.split("\n");
  const inicioIngredientes = linhas.findIndex((l) => /^\s*ingredientes\s*:?\s*$/i.test(l));
  const inicioPreparo = linhas.findIndex((l) => /^\s*modo de preparo\s*:?\s*$/i.test(l));
  if (inicioIngredientes < 0) return { ingredientes: [], preparo: texto.trim() };
  const fim = inicioPreparo > inicioIngredientes ? inicioPreparo : linhas.length;
  const ingredientes = separarIngredientes(linhas.slice(inicioIngredientes + 1, fim).filter((l) => l.trim()));
  const preparo = inicioPreparo >= 0 ? linhas.slice(inicioPreparo + 1).join("\n").trim() : "";
  return { ingredientes, preparo };
}

const normalizar = (texto: string) => texto.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

/** O ingrediente está na lista do que falta, que a API mandou? */
export function falta(ingrediente: string, faltam: string[]): boolean {
  const alvo = normalizar(ingrediente);
  return faltam.some((f) => normalizar(f) === alvo);
}

/** Linha do cartão, antes de abrir a receita. */
export function resumoDoQueFalta(sugestao: SugestaoDeReceita): string {
  const n = sugestao.faltam.length;
  if (!sugestao.lista_completa) return "A base não separa os ingredientes desta receita: confira na receita";
  if (n === 0) return "Não falta nenhum ingrediente (sal, água e óleo contam como básicos)";
  const nomes = sugestao.faltam.slice(0, 3).map(nomeCurto).join(", ");
  return `Falta${n > 1 ? "m" : ""} ${n} ingrediente${n > 1 ? "s" : ""}: ${nomes}${n > 3 ? "…" : ""}`;
}

/** "600g de linguiça sem a pele" → "linguiça sem a pele": quantidade e medida saem do cartão. */
export function nomeCurto(ingrediente: string): string {
  const sem = ingrediente
    .replace(/\(.*?\)/g, "")
    .replace(/^\s*[\d½¼¾⅓/.,\s]+\s*(kg|g|ml|l|litros?|x[ií]caras?( \(ch[aá]\))?|colheres?( \((sopa|ch[aá])\))?|copos?|dentes?|latas?|vidros?|pacotes?|unidades?)?\s*(de\s+)?/i, "")
    .trim();
  return (sem || ingrediente).replace(/[,;.]+$/, "");
}

/** "Como funciona" da tela Receitas (#144), no mesmo formato das telas Recibo e Verificar. */
export const PASSOS_DAS_RECEITAS = [
  { figura: "cenoura", titulo: "Diga o que tem em casa", texto: "Liste os ingredientes, como arroz, ovo e tomate, ou faça uma pergunta sobre alimentação." },
  { figura: "miauricio", titulo: "O Miau-ricio busca na base", texto: "Ele procura em receitas e em guias oficiais, como o Guia Alimentar para a População Brasileira." },
  { figura: "passos/livro", titulo: "Você recebe a receita com as fontes", texto: "Com os ingredientes que faltam e os números [1], [2] ligados às fontes. Toque numa sugestão para ver o preparo." },
];

/**
 * Modo de preparo corrido → passos numerados, uma frase por passo, e a dica à parte. Tira a
 * numeração que o texto já tenha ("1.", "2)", "-") e separa frases grudadas ("cozimento.Espere").
 */
export function passosDoPreparo(preparo: string): { passos: string[]; dica: string | null } {
  let dica: string | null = null;
  const passos: string[] = [];
  for (const bruta of preparo.split(/\n+/)) {
    const linha = bruta.trim().replace(/^(passo\s*)?\d+\s*[.):-]\s*|^[-•*]\s*/i, "").trim();
    if (!linha) continue;
    const comoDica = linha.match(/^dicas?\s*:\s*(.+)$/i);
    if (comoDica) { dica = dica ? `${dica} ${comoDica[1]}` : comoDica[1]; continue; }
    // Quebra depois de . ! ? quando vem uma letra maiúscula (com ou sem espaço); "1.5" e "190° C)" ficam.
    for (const frase of linha.split(/(?<=[.!?])\s*(?=[A-ZÀ-Ý])/)) {
      if (frase.trim()) passos.push(frase.trim());
    }
  }
  return { passos, dica };
}
