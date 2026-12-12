// @vitest-environment jsdom
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { avaliarResposta, MOTIVOS_DA_AVALIACAO } from "../api/consentimento";
import { ProblemaDaApi } from "../api/problemas";
import { lerEventos } from "../api/sse";
import { AvaliacaoDaResposta } from "../componentes/AvaliacaoDaResposta";
import { TextoDoTermo } from "../componentes/TermoDeConsentimento";
import { lerMarkdown } from "../util/markdown";
import { aplicarEvento, RESPOSTA_INICIAL } from "../util/mia";

// o cliente gerado não monta URL relativa fora do navegador: a chamada à API é simulada
vi.mock("../api/consentimento", async (original) => ({
  ...(await original<typeof import("../api/consentimento")>()),
  avaliarResposta: vi.fn(async () => undefined),
}));

afterEach(() => {
  vi.mocked(avaliarResposta).mockReset();
  document.body.innerHTML = "";
});

function mostrar(elemento: ReturnType<typeof createElement>) {
  const lugar = document.createElement("div");
  document.body.append(lugar);
  act(() => createRoot(lugar).render(elemento));
  return lugar;
}

describe("Markdown do termo", () => {
  it("lê títulos, parágrafos, listas e tabelas, sem ênfase", () => {
    const blocos = lerMarkdown([
      "# Termo",
      "",
      "**Versão 1.** Leia antes.",
      "continua aqui.",
      "",
      "| Dado | Onde |",
      "| --- | --- |",
      "| Perguntas | Langfuse |",
      "",
      "- saber os dados;",
      "- pedir a exclusão.",
    ].join("\n"));
    expect(blocos).toEqual([
      { tipo: "titulo", nivel: 1, texto: "Termo" },
      { tipo: "paragrafo", texto: "Versão 1. Leia antes. continua aqui." },
      { tipo: "tabela", cabecalho: ["Dado", "Onde"], linhas: [["Perguntas", "Langfuse"]] },
      { tipo: "lista", itens: ["saber os dados;", "pedir a exclusão."] },
    ]);
  });
  it("nunca monta HTML a partir do texto", () => {
    const lugar = mostrar(createElement(TextoDoTermo, { texto: "<img src=x onerror=alert(1)>" }));
    expect(lugar.querySelector("img")).toBeNull();
    expect(lugar.textContent).toContain("<img");
  });
});

describe("Avaliação da pessoa", () => {
  it("o evento de fim da Mia traz o id da resposta", async () => {
    const corpo = new ReadableStream({
      start(c) { c.enqueue(new TextEncoder().encode('event: fim\ndata: {"id_da_resposta": "abc"}\n\n')); c.close(); },
    });
    const eventos = [];
    for await (const e of lerEventos(new Response(corpo))) eventos.push(e);
    expect(eventos).toEqual([{ tipo: "fim", idDaResposta: "abc" }]);
    expect(aplicarEvento(RESPOSTA_INICIAL, eventos[0]).idDaResposta).toBe("abc");
  });
  it("o 👍 envia na hora e agradece", async () => {
    const lugar = mostrar(createElement(AvaliacaoDaResposta, { idDaResposta: "trace-1" }));
    await act(async () => { (lugar.querySelector('[aria-label="Sim, ajudou"]') as HTMLButtonElement).click(); });
    const [id, , avaliacao] = vi.mocked(avaliarResposta).mock.calls[0];
    expect(id).toBe("trace-1");
    expect(avaliacao).toEqual({ util: true, motivo: null, comentario: null });
    expect(lugar.textContent).toContain("Obrigado pela avaliação!");
  });
  it("o 👎 manda o motivo e o comentário", async () => {
    const lugar = mostrar(createElement(AvaliacaoDaResposta, { idDaResposta: "trace-1" }));
    act(() => { (lugar.querySelector('[aria-label="Não ajudou"]') as HTMLButtonElement).click(); });
    const motivo = lugar.querySelector("select") as HTMLSelectElement;
    const comentario = lugar.querySelector('[aria-label="Comentário"]') as HTMLInputElement;
    act(() => {
      motivo.value = "nao_encontrou_receita";
      motivo.dispatchEvent(new Event("change", { bubbles: true }));
    });
    expect(comentario.placeholder).toBe("Qual receita você procurava?");
    act(() => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(comentario, "  torta de chuchu ");
      comentario.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => { (lugar.querySelector("form") as HTMLFormElement).requestSubmit(); });
    expect(vi.mocked(avaliarResposta).mock.calls[0][2]).toEqual({ util: false, motivo: "nao_encontrou_receita", comentario: "torta de chuchu" });
  });
  it("mostra o erro da API sem perder a avaliação na tela", async () => {
    vi.mocked(avaliarResposta).mockRejectedValueOnce(new ProblemaDaApi({ title: "Not Found", status: 404, detail: "Esta resposta não pode mais ser avaliada." }));
    const lugar = mostrar(createElement(AvaliacaoDaResposta, { idDaResposta: "velha" }));
    await act(async () => { (lugar.querySelector('[aria-label="Sim, ajudou"]') as HTMLButtonElement).click(); });
    expect(lugar.querySelector('[role="alert"]')?.textContent).toBe("Esta resposta não pode mais ser avaliada.");
  });
  // specs/186-receitas-e-recibos: o 👎 que abre a busca avisa a pessoa e chama o aviso global
  it("o 👎 que abre uma busca diz que o Miau-ricio vai procurar na web", async () => {
    vi.mocked(avaliarResposta).mockResolvedValueOnce({ id: "b-1", alimentos: ["banana", "manga", "melão"], situacao: "buscando" });
    const aberta = vi.fn();
    window.addEventListener("economia:busca-aberta", aberta);
    const lugar = mostrar(createElement(AvaliacaoDaResposta, { idDaResposta: "trace-1" }));
    act(() => { (lugar.querySelector('[aria-label="Não ajudou"]') as HTMLButtonElement).click(); });
    await act(async () => { (lugar.querySelector("form") as HTMLFormElement).requestSubmit(); });
    expect(lugar.textContent).toContain("O Miau-ricio vai procurar receitas com banana, manga e melão na web");
    expect(aberta).toHaveBeenCalledOnce();
    window.removeEventListener("economia:busca-aberta", aberta);
  });
  it("as buscas que terminaram e a pessoa não viu viram aviso", async () => {
    const { buscasParaAvisar, tituloDoAviso } = await import("../util/buscas");
    const base = { alimentos: ["melão"], criada_em: "2026-12-11T19:00:00Z", concluida_em: null, aviso: "", receitas: [] };
    const receita = { titulo: "Salada de melão", usa: [], faltam: [], fonte: "Vitat", url: null, licenca: "a conferir", receita: "", lista_completa: true, comparada: false };
    const buscas = [
      { ...base, id: "1", situacao: "buscando" as const, vista: false },
      { ...base, id: "2", situacao: "concluida" as const, vista: false, receitas: [receita] },
      { ...base, id: "3", situacao: "sem_resultado" as const, vista: true },
      { ...base, id: "4", situacao: "sem_resultado" as const, vista: false },
    ];
    expect(buscasParaAvisar(buscas).map((b) => b.id)).toEqual(["2", "4"]);
    expect(tituloDoAviso(buscas[1])).toBe("🐾 O Miau-ricio achou 1 receita com melão");
    expect(tituloDoAviso(buscas[3])).toBe("🐾 O Miau-ricio não achou receitas com melão na web");
  });
  it("o 👎 abre os motivos", () => {
    const lugar = mostrar(createElement(AvaliacaoDaResposta, { idDaResposta: "trace-1" }));
    act(() => { (lugar.querySelector('[aria-label="Não ajudou"]') as HTMLButtonElement).click(); });
    const opcoes = [...lugar.querySelectorAll("option")].map((o) => o.value).filter(Boolean);
    expect(opcoes).toEqual(MOTIVOS_DA_AVALIACAO.map((m) => m.valor));
  });
});

describe("Conta e receita", () => {
  const resposta = {
    texto: "Faça a torta [1].",
    encontrou: true,
    fontes: [{ numero: 1, titulo: "Torta de Chuchu", descricao: "Torta de Chuchu. afrodite.json", url: "https://exemplo.test/t", licenca: null, tipo: "receita" as const }],
    ingredientes_disponiveis: ["chuchu"],
    faltando: [{ receita: "Torta de Chuchu", ingredientes: ["ovo", "farinha"] }],
    trechos_recuperados: [],
    limiar: 0.845,
    segundos: 3,
    sugestoes: [],
    receitas: [{
      numero: 1, titulo: "Torta de Chuchu", usa: ["chuchu"], faltam: ["ovo", "farinha"], fonte: "Torta de Chuchu. afrodite.json https://exemplo.test/t",
      url: "https://exemplo.test/t", licenca: null, lista_completa: true, comparada: true,
      receita: "Ingredientes:\n- 2 chuchus\n- ovo\n- farinha\n\nModo de preparo:\nMisture e asse.",
    }],
  };

  // specs/186-receitas-e-recibos: a receita citada abre a janela com a receita completa
  it("a receita citada vira um cartão que abre a janela da receita", async () => {
    const { TextoComFontes } = await import("../componentes/RespostaDoMiauricio");
    const lugar = mostrar(createElement(TextoComFontes, { resposta, id: 1 }));
    const cartao = lugar.querySelector(".cartao-sugestao") as HTMLButtonElement;
    expect(cartao.textContent).toContain("[1] Torta de Chuchu");
    expect(cartao.textContent).toContain("Faltam 2 ingredientes: ovo, farinha");
    // com os cartões, o bloco "Ingredientes que faltam" não se repete
    expect(lugar.querySelector(".faltando")).toBeNull();
    act(() => cartao.click());
    const janela = document.querySelector(".janela-receita")!;
    expect(janela.textContent).toContain("Misture e asse.");
    expect(janela.textContent).toContain("Baixar imagem da receita");
  });

  it("a citação [n] de uma receita também abre a janela", async () => {
    const { TextoComFontes } = await import("../componentes/RespostaDoMiauricio");
    const lugar = mostrar(createElement(TextoComFontes, { resposta, id: 2 }));
    act(() => (lugar.querySelector("a.citacao") as HTMLAnchorElement).click());
    expect(document.querySelector(".janela-receita h2")?.textContent).toBe("Torta de Chuchu");
  });

  it("a imagem da receita tem o título, o que falta, os ingredientes e a fonte", async () => {
    const { conteudoDaImagem, nomeDaImagem, quebrarLinhas } = await import("../util/imagemDaReceita");
    const linhas = conteudoDaImagem(resposta.receitas[0], new Date(2026, 11, 11));
    expect(linhas[1]).toEqual({ tipo: "titulo", texto: "Torta de Chuchu" });
    expect(linhas).toContainEqual({ tipo: "falta", texto: "🛒 Falta: ovo, farinha" });
    expect(linhas).toContainEqual({ tipo: "falta", texto: "🛒 ovo" });
    expect(linhas).toContainEqual({ tipo: "corpo", texto: "• 2 chuchus" });
    expect(linhas).toContainEqual({ tipo: "nota", texto: "Torta de Chuchu. afrodite.json · https://exemplo.test/t" });
    expect(nomeDaImagem("Torta de Chuchu")).toBe("receita-torta-de-chuchu.png");
    expect(quebrarLinhas("um dois tres quatro", 9, (t) => t.length)).toEqual(["um dois", "tres", "quatro"]);
  });

  it("o histórico mostra o negrito sem os asteriscos", async () => {
    const { TextoComNegrito } = await import("../componentes/HistoricoDeConversas");
    const lugar = mostrar(createElement(TextoComNegrito, { texto: "**Loucura de Manga:** bata tudo." }));
    expect(lugar.textContent).toBe("Loucura de Manga: bata tudo.");
    expect(lugar.querySelector("b")?.textContent).toBe("Loucura de Manga:");
  });

  it("o link do e-mail volta com o aviso certo", async () => {
    const { avisoDaVerificacao } = await import("../telas/Acesso");
    expect(avisoDaVerificacao("?email=verificado")).toContain("confirmado");
    expect(avisoDaVerificacao("?email=link-invalido")).toContain("venceu");
    expect(avisoDaVerificacao("")).toBeNull();
  });

  it("a janela do link enviado diz para onde foi o e-mail", async () => {
    const { textoDoLinkEnviado } = await import("../telas/Acesso");
    expect(textoDoLinkEnviado("ana@exemplo.test", false)).toBe("Enviamos um link para ana@exemplo.test. Abra o e-mail para confirmar a conta e depois entre.");
    expect(textoDoLinkEnviado("ana@exemplo.test", true)).toContain("Se existir uma conta para ana@exemplo.test, mandamos um novo link.");
  });

  it("a conta passa o identificador dela para o navegador", async () => {
    const { adotarIdentificador, identificadorAnonimo } = await import("../util/identificadores");
    const guardado = new Map<string, string>();
    const armazenamento = { getItem: (k: string) => guardado.get(k) ?? null, setItem: (k: string, v: string) => void guardado.set(k, v) };
    adotarIdentificador("nao-e-uuid", armazenamento);
    expect(guardado.size).toBe(0);
    adotarIdentificador("3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c", armazenamento);
    expect(identificadorAnonimo(armazenamento)).toBe("3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c");
  });
});
