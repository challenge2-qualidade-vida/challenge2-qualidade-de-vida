// Receita sugerida (spec 24, item 4): seções do texto, o que falta e o resumo do cartão.
import { describe, expect, it } from "vitest";
import { falta, nomeCurto, resumoDoQueFalta, secoesDaReceita, separarIngredientes, type SugestaoDeReceita } from "../util/receitas";

const sugestao = (parcial: Partial<SugestaoDeReceita>): SugestaoDeReceita => ({
  titulo: "Receita", usa: ["arroz"], faltam: [], fonte: "Fonte", url: null, licenca: null, receita: "", lista_completa: true, ...parcial,
});

describe("Texto da receita", () => {
  it("separa os ingredientes, um por item, e o modo de preparo", () => {
    const texto = "Ingredientes:\n- 1 Kg de bacalhau; 2 xícaras de arroz.\n- • 4 ovos• 1 cebola\n\nModo de preparo:\nCozinhe.\nSirva.";
    expect(secoesDaReceita(texto)).toEqual({
      ingredientes: ["1 Kg de bacalhau", "2 xícaras de arroz", "4 ovos", "1 cebola"],
      preparo: "Cozinhe.\nSirva.",
    });
  });
  it("sem as seções, o texto inteiro vira o preparo", () => {
    expect(secoesDaReceita("Misture tudo.")).toEqual({ ingredientes: [], preparo: "Misture tudo." });
    expect(secoesDaReceita("Ingredientes:\n- ovo")).toEqual({ ingredientes: ["ovo"], preparo: "" });
  });
  it("marca o que falta comparando sem acento nem maiúsculas", () => {
    expect(falta("Farinha de Pão", ["farinha de pao"])).toBe(true);
    expect(falta("ovo", ["farinha"])).toBe(false);
    expect(separarIngredientes(["- a; b", "• c"])).toEqual(["a", "b", "c"]);
  });
});

describe("Resumo do cartão", () => {
  it("conta o que falta com o nome curto", () => {
    expect(resumoDoQueFalta(sugestao({ faltam: ["600g de linguiça sem a pele"] }))).toBe("Falta 1 ingrediente: linguiça sem a pele");
    expect(resumoDoQueFalta(sugestao({ faltam: ["a", "b", "c", "d"] }))).toBe("Faltam 4 ingredientes: a, b, c…");
    expect(resumoDoQueFalta(sugestao({}))).toMatch(/Não falta nenhum ingrediente/);
    expect(resumoDoQueFalta(sugestao({ lista_completa: false }))).toMatch(/não separa os ingredientes/);
  });
  it("tira quantidade e medida do nome", () => {
    expect(nomeCurto("200g de queijo bola picadinho (1 2/3 xícara de chá)")).toBe("queijo bola picadinho");
    expect(nomeCurto("1 Kg de bacalhau do porto limpo")).toBe("bacalhau do porto limpo");
    expect(nomeCurto("2 xícaras (chá) de arroz cru")).toBe("arroz cru");
    expect(nomeCurto("Alecrim picadinho")).toBe("Alecrim picadinho");
  });
});
