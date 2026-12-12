// "Como funciona" e exemplos de primeiro uso (ajuda no contexto, sem tour).
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { verificacaoFalsa } from "./exemplos/verificacao";
import { ComoFunciona, comecaAberta } from "../componentes/ComoFunciona";
import { EXEMPLOS_DE_ALEGACAO, PASSOS_DA_VERIFICACAO, problemaDaAlegacao } from "../util/verificacao";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// O jsdom do projeto não traz localStorage: um armazenamento em memória basta para o teste.
const guardado = new Map<string, string>();
beforeEach(() => {
  guardado.clear();
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => guardado.get(k) ?? null,
    setItem: (k: string, v: string) => { guardado.set(k, v); },
  });
});

let raiz: ReturnType<typeof createRoot> | null = null;
function mostrar(chave: string) {
  const lugar = document.createElement("div");
  document.body.append(lugar);
  raiz = createRoot(lugar);
  act(() => raiz!.render(createElement(ComoFunciona, { chave, passos: PASSOS_DA_VERIFICACAO })));
  return lugar;
}
afterEach(() => { if (raiz) act(() => raiz!.unmount()); raiz = null; document.body.innerHTML = ""; vi.unstubAllGlobals(); });

describe("Como funciona", () => {
  it("abre na primeira visita com os passos numerados", () => {
    const caixa = mostrar("verificar").querySelector("details")!;
    expect(caixa.open).toBe(true);
    expect(caixa.querySelectorAll("li")).toHaveLength(3);
    expect(caixa.textContent).toMatch(/1\. Escreva o que você ouviu/);
  });
  it("lembra quando a pessoa oculta", () => {
    const caixa = mostrar("verificar").querySelector("details")!;
    act(() => { caixa.open = false; caixa.dispatchEvent(new Event("toggle")); });
    expect(localStorage.getItem("economia-como-funciona-verificar")).toBe("fechada");
    act(() => raiz!.unmount()); raiz = null;
    expect(mostrar("verificar").querySelector("details")!.open).toBe(false);
  });
});

describe("Exemplos de primeiro uso da tela Verificar", () => {
  it("são alegações válidas que os exemplos respondem (um aprovado direto e um com retorno)", () => {
    for (const exemplo of EXEMPLOS_DE_ALEGACAO) expect(problemaDaAlegacao(exemplo)).toBeNull();
    expect(EXEMPLOS_DE_ALEGACAO.map((e) => verificacaoFalsa(e).retornos)).toEqual([0, 1]);
  });
});

describe("Como funciona nas telas de chat (#144)", () => {
  it("abre na primeira visita e depois começa recolhido", () => {
    expect(comecaAberta(null, true)).toBe(true);
    expect(comecaAberta("vista", true)).toBe(false);
  });
  it("respeita a escolha da pessoa", () => {
    expect(comecaAberta("aberta", true)).toBe(true);
    expect(comecaAberta("fechada", true)).toBe(false);
  });
  it("nas outras telas continua aberto até a pessoa fechar", () => {
    expect(comecaAberta(null, false)).toBe(true);
    expect(comecaAberta("vista", false)).toBe(true);
    expect(comecaAberta("fechada", false)).toBe(false);
  });
});

describe("Sugestões clicáveis de Verificar e Recibo", () => {
  it("as frases de Verificar começam pelos exemplos e passam na conferência", async () => {
    const { SUGESTOES_DE_ALEGACAO } = await import("../util/verificacao");
    expect(SUGESTOES_DE_ALEGACAO.slice(0, EXEMPLOS_DE_ALEGACAO.length)).toEqual(EXEMPLOS_DE_ALEGACAO);
    for (const frase of SUGESTOES_DE_ALEGACAO) expect(problemaDaAlegacao(frase)).toBeNull();
  });
  it("as perguntas do Recibo não se repetem e cabem num botão", async () => {
    const { SUGESTOES_DO_RECIBO } = await import("../util/documentos");
    expect(new Set(SUGESTOES_DO_RECIBO).size).toBe(SUGESTOES_DO_RECIBO.length);
    for (const pergunta of SUGESTOES_DO_RECIBO) expect(pergunta.length).toBeLessThanOrEqual(45);
  });
});

describe("Cronômetro da espera", () => {
  it("mostra minutos e segundos com dois dígitos", async () => {
    const { tempoDecorrido } = await import("../util/formato");
    expect(tempoDecorrido(0)).toBe("0:00");
    expect(tempoDecorrido(7_400)).toBe("0:07");
    expect(tempoDecorrido(92_000)).toBe("1:32");
    expect(tempoDecorrido(-500)).toBe("0:00");
  });
});

describe("Modo de preparo em passos", () => {
  it("separa as frases em passos numerados e a dica à parte", async () => {
    const { passosDoPreparo } = await import("../util/receitas");
    const texto = "Coloque o ovo numa panela. Abaixe o fogo e conte 5 minutos. Retire o ovo.Espere esfriar.\nFrite em óleo bem quente (190° C) até dourar. Sirva.\nDica: Se quiser, use ovo de codorna.";
    expect(passosDoPreparo(texto)).toEqual({
      passos: ["Coloque o ovo numa panela.", "Abaixe o fogo e conte 5 minutos.", "Retire o ovo.", "Espere esfriar.", "Frite em óleo bem quente (190° C) até dourar.", "Sirva."],
      dica: "Se quiser, use ovo de codorna.",
    });
  });
  it("tira a numeração que o texto já traz e mantém números decimais", async () => {
    const { passosDoPreparo } = await import("../util/receitas");
    expect(passosDoPreparo("1. Misture 1.5 xícara de farinha.\n2) Asse por 30 min.\n- Sirva")).toEqual({
      passos: ["Misture 1.5 xícara de farinha.", "Asse por 30 min.", "Sirva"], dica: null,
    });
  });
});
