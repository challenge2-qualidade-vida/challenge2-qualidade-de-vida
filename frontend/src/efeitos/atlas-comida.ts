// Ordem dos alimentos em img/comida.webp (grade de 7 colunas e 4 linhas). A cena 3D e o
// "Como funciona" usam o mesmo desenho (#144).
export const ATLAS = ["tomate", "banana", "ovo", "arroz", "cenoura", "laranja", "feijao_carioca", "repolho", "abobora", "leite", "frango_coxa", "macarrao", "maca", "batata", "mandioca", "cebola", "feijao_preto", "lentilha", "farinha_mandioca", "aveia", "acucar", "oleo_soja", "sardinha", "frango_peito", "patinho", "lombo_porco", "mucarela", "pao_frances"];
export const COLUNAS_ATLAS = 7, LINHAS_ATLAS = 4;

/** Posição do alimento no atlas, em CSS (`background-position` com `background-size` 700% 400%). */
export function posicaoNoAtlas(alimento: string): string | null {
  const n = ATLAS.indexOf(alimento);
  if (n < 0) return null;
  const coluna = n % COLUNAS_ATLAS, linha = Math.floor(n / COLUNAS_ATLAS);
  return `${(coluna / (COLUNAS_ATLAS - 1)) * 100}% ${(linha / (LINHAS_ATLAS - 1)) * 100}%`;
}
