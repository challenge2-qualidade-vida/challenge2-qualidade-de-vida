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
  };

  it("monta o arquivo da receita com a pergunta, o que falta e as fontes", async () => {
    const { receitaEmTexto, nomeDoArquivo, temReceita } = await import("../util/receita");
    const texto = receitaEmTexto("Tem receita com chuchu?", resposta, new Date(2026, 11, 10));
    expect(texto).toContain("Pergunta: Tem receita com chuchu?");
    expect(texto).toContain("- Torta de Chuchu: ovo, farinha");
    expect(texto).toContain("[1] Torta de Chuchu. afrodite.json (https://exemplo.test/t)");
    expect(nomeDoArquivo("Tem receita?", resposta)).toBe("receita-torta-de-chuchu.txt");
    expect(temReceita({ ...resposta, encontrou: false })).toBe(false);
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
