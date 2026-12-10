// Leitura mínima do Markdown do termo de consentimento (H6): títulos, parágrafos, listas e tabelas.
// Função pura, sem HTML: a tela monta os elementos, então o texto nunca vira HTML executável.

export type BlocoDeTexto =
  | { tipo: "titulo"; nivel: 1 | 2 | 3; texto: string }
  | { tipo: "paragrafo"; texto: string }
  | { tipo: "lista"; itens: string[] }
  | { tipo: "tabela"; cabecalho: string[]; linhas: string[][] };

const celulas = (linha: string) => linha.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
const ehSeparador = (linha: string) => /^\|?\s*:?-{3,}/.test(linha.trim());

/** Tira a marcação de ênfase (**negrito**), que a tela mostra como texto simples. */
export const semEnfase = (texto: string) => texto.replace(/\*\*(.+?)\*\*/g, "$1");

export function lerMarkdown(texto: string): BlocoDeTexto[] {
  const blocos: BlocoDeTexto[] = [];
  const linhas = texto.split("\n");
  let i = 0;
  while (i < linhas.length) {
    const linha = linhas[i].trim();
    if (!linha) { i++; continue; }
    const titulo = /^(#{1,3})\s+(.*)$/.exec(linha);
    if (titulo) {
      blocos.push({ tipo: "titulo", nivel: titulo[1].length as 1 | 2 | 3, texto: semEnfase(titulo[2]) });
      i++;
    } else if (linha.startsWith("|")) {
      const cabecalho = celulas(linha).map(semEnfase);
      const corpo: string[][] = [];
      i++;
      if (i < linhas.length && ehSeparador(linhas[i])) i++;
      while (i < linhas.length && linhas[i].trim().startsWith("|")) corpo.push(celulas(linhas[i++]).map(semEnfase));
      blocos.push({ tipo: "tabela", cabecalho, linhas: corpo });
    } else if (linha.startsWith("- ")) {
      const itens: string[] = [];
      while (i < linhas.length && linhas[i].trim().startsWith("- ")) itens.push(semEnfase(linhas[i++].trim().slice(2)));
      blocos.push({ tipo: "lista", itens });
    } else {
      const partes: string[] = [];
      while (i < linhas.length && linhas[i].trim() && !/^(#|\||- )/.test(linhas[i].trim())) partes.push(linhas[i++].trim());
      blocos.push({ tipo: "paragrafo", texto: semEnfase(partes.join(" ")) });
    }
  }
  return blocos;
}
