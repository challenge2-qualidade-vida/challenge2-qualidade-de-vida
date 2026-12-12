// Cenários de specs/sem-issue-chat-da-mia/cenarios.feature, do lado da tela.
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { enviarMensagem, lerEventos, type BlocosDaMia, type EventoDaConversa } from "../api/sse";
import { ProblemaDaApi } from "../api/problemas";
import { ProvedorDeNavegacao } from "../estado/navegacao";
import { CorpoDaResposta, Mia } from "../telas/Mia";
import {
  MENSAGEM_DO_ARRASTE, RESPOSTA_INICIAL, aplicarEvento, arquivoSolto, arrastaArquivo, avisoParaMostrar, fotoDoAgente, mostrarReceitasComFontes, problemaDoAnexo, situacaoDaResposta,
  type RespostaDaMia,
} from "../util/mia";
import { documentoFalso } from "./exemplos/documentos";
import { verificacaoFalsa } from "./exemplos/verificacao";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const stream = (pedacos: string[]) =>
  new Response(new ReadableStream<Uint8Array>({ start(c) { pedacos.forEach((p) => c.enqueue(new TextEncoder().encode(p))); c.close(); } }));

const receitas = {
  texto: "Faça um bolo de banana [1].", encontrou: true, ingredientes_disponiveis: [], faltando: [], trechos_recuperados: [], limiar: 0.8, segundos: 4.2, sugestoes: [],
  fontes: [{ numero: 1, titulo: "Aproveitamento", descricao: "Aproveitamento de alimentos (EconoMIA)", url: null, licenca: null, tipo: "conhecimento" as const }],
};
const blocos = (parcial: Partial<BlocosDaMia>): BlocosDaMia => ({ agente: "miauricio", intencao: "receitas_e_alimentacao", aviso: null, receitas: null, veredito: null, documento: null, ...parcial });
const comEventos = (eventos: EventoDaConversa[]) => eventos.reduce(aplicarEvento, RESPOSTA_INICIAL);

let raiz: ReturnType<typeof createRoot> | null = null;
function mostrar(resposta: RespostaDaMia, aoRevisar?: (id: string, acoes: unknown[]) => Promise<void>) {
  const lugar = document.createElement("div");
  document.body.append(lugar);
  raiz = createRoot(lugar);
  act(() => raiz!.render(createElement(CorpoDaResposta, { resposta, id: 1, aoRevisar })));
  return lugar;
}
afterEach(() => { if (raiz) act(() => raiz!.unmount()); raiz = null; document.body.innerHTML = ""; });

describe("SSE do chat da Mia", () => {
  it("entrega os eventos agente, tarefa, texto, blocos e fim, mesmo quebrados entre pedaços", async () => {
    const pedacos = [
      'event: agente\ndata: {"agente": "recibaldo", "intencao": "ler_recibo"}\n\nevent: tar',
      'efa\ndata: {"id": "doc-1"}\n\nevent: texto\ndata: "Li uma nota."\n\n',
      'event: blocos\ndata: {"agente": "recibaldo", "aviso": null}\n\nevent: fim\ndata: {}\n\n',
    ];
    const eventos = [];
    for await (const e of lerEventos(stream(pedacos))) eventos.push(e);
    expect(eventos).toEqual([
      { tipo: "agente", agente: "recibaldo", intencao: "ler_recibo" },
      { tipo: "tarefa", id: "doc-1" },
      { tipo: "texto", texto: "Li uma nota." },
      { tipo: "blocos", blocos: { agente: "recibaldo", aviso: null } },
      { tipo: "fim", idDaResposta: null },
    ]);
  });
  it("lê o evento de erro como Problem Details", async () => {
    const eventos = [];
    for await (const e of lerEventos(stream(['event: erro\ndata: {"title": "Serviço indisponível", "status": 503, "detail": "Tente de novo."}\n\n']))) eventos.push(e);
    expect(eventos[0].tipo).toBe("erro");
    expect((eventos[0] as { problema: ProblemaDaApi }).problema.status).toBe(503);
  });
  it("manda o texto, a foto e o identificador num multipart", async () => {
    const buscar = vi.fn(async (_url: string, _opcoes: RequestInit) => stream(['event: fim\ndata: {}\n\n']));
    const foto = new File([new Uint8Array(10)], "nota.jpg", { type: "" });
    await enviarMensagem("abc", { texto: "Quanto deu?", arquivo: foto, mime: "image/jpeg", identificador: "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c" }, buscar as unknown as typeof fetch);
    const [url, opcoes] = buscar.mock.calls[0];
    expect(url).toBe("/api/v1/conversas/abc/mensagens");
    const corpo = opcoes.body as FormData;
    expect(corpo.get("texto")).toBe("Quanto deu?");
    expect((corpo.get("arquivo") as File).type).toBe("image/jpeg");
    expect((opcoes.headers as Record<string, string>)["X-Identificador-Anonimo"]).toBe("3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c");
  });
  it("transforma o erro HTTP em Problem Details", async () => {
    const buscar = async () => new Response(JSON.stringify({ title: "Conversa não encontrada", status: 404 }), { status: 404, headers: { "Content-Type": "application/problem+json" } });
    await expect(enviarMensagem("x", { texto: "oi" }, buscar as unknown as typeof fetch)).rejects.toMatchObject({ status: 404 });
  });
});

describe("Cada evento muda a resposta na tela", () => {
  it("diz quem a Mia chamou e que o Recibaldo está lendo", () => {
    expect(situacaoDaResposta(RESPOSTA_INICIAL)).toMatch(/entendendo o pedido/);
    const chamou = comEventos([{ tipo: "agente", agente: "miauricio", intencao: "receitas_e_alimentacao" }]);
    expect(situacaoDaResposta(chamou)).toMatch(/chamou o Miau-ricio/);
    expect(fotoDoAgente(chamou.agente)).toBe("img/miauricio.webp");
    const verificando = comEventos([{ tipo: "agente", agente: "mia", intencao: "verificar_alegacao" }]);
    expect(situacaoDaResposta(verificando)).toMatch(/verificando a alegação/);
    const lendo = comEventos([{ tipo: "agente", agente: "recibaldo", intencao: "ler_recibo" }, { tipo: "tarefa", id: "doc-1" }]);
    expect(lendo.documentoId).toBe("doc-1");
    expect(situacaoDaResposta(lendo)).toMatch(/Recibaldo está lendo/);
    const pronto = comEventos([{ tipo: "texto", texto: "Li." }, { tipo: "blocos", blocos: blocos({}) }, { tipo: "fim", idDaResposta: null }]);
    expect(situacaoDaResposta(pronto)).toBeNull();
    expect(pronto.terminou && !pronto.lendo).toBe(true);
    expect(comEventos([{ tipo: "erro", problema: new ProblemaDaApi({ title: "x", status: 503, detail: "Indisponível." }) }]).erro).toBe("Indisponível.");
  });
});

describe("Pergunta sobre alimentação vai ao Miau-ricio", () => {
  it("mostra o texto com as citações ligadas às fontes", () => {
    const resposta = comEventos([{ tipo: "texto", texto: receitas.texto }, { tipo: "blocos", blocos: blocos({ receitas }) }, { tipo: "fim", idDaResposta: null }]);
    expect(mostrarReceitasComFontes(resposta.blocos)).toBe(true);
    const lugar = mostrar(resposta);
    expect(lugar.querySelector(".citacao")?.getAttribute("href")).toBe("#fonte-1-1");
    expect(lugar.querySelector(".fontes-resposta")?.textContent).toMatch(/Aproveitamento de alimentos/);
  });
});

describe("Sem receita com todos os ingredientes, sugere as mais próximas", () => {
  const molett = {
    titulo: "Ovo molett", usa: ["ovo"], faltam: ["Farinha de trigo", "Farinha de pão grossa"], lista_completa: true,
    fonte: "Ovo molett. afrodite.json (dataset no GitHub). Licença: Não declarada. https://exemplo.org", url: "https://exemplo.org", licenca: null,
    receita: "Ingredientes:\n- 1 ovo extra ou caipira\n- Farinha de trigo\n- Farinha de pão grossa\n\nModo de preparo:\nEmpane e frite.",
  };
  const comSugestoes = {
    ...receitas, encontrou: false, fontes: [],
    texto: "Não encontrei na base de conhecimento uma receita com arroz, bife e ovo juntos. Estas são as mais próximas:\n\n- Ovo molett: usa ovo",
    sugestoes: [molett],
  };
  it("mostra no cartão o que você tem e o que falta, antes de abrir", () => {
    const lugar = mostrar(comEventos([{ tipo: "blocos", blocos: blocos({ receitas: comSugestoes }) }, { tipo: "fim", idDaResposta: null }]));
    expect(lugar.querySelectorAll(".paragrafo-resposta")).toHaveLength(1);
    expect(lugar.querySelector(".paragrafo-resposta")?.textContent).toMatch(/arroz, bife e ovo juntos/);
    const cartao = lugar.querySelector(".cartao-sugestao");
    expect(cartao?.querySelector(".tem")?.textContent).toBe("✅ Você tem: ovo");
    expect(cartao?.querySelector(".falta")?.textContent).toBe("🛒 Faltam 2 ingredientes: Farinha de trigo, Farinha de pão grossa");
    expect(document.querySelector('[role="dialog"]')).toBeNull();
  });
  it("abre a receita numa janela com o que falta marcado e o modo de preparo, e fecha no Esc", () => {
    const lugar = mostrar(comEventos([{ tipo: "blocos", blocos: blocos({ receitas: comSugestoes }) }, { tipo: "fim", idDaResposta: null }]));
    act(() => { (lugar.querySelector(".cartao-sugestao") as HTMLElement).click(); });
    const janela = document.querySelector('[role="dialog"]');
    expect(janela?.querySelector("h2")?.textContent).toBe("Ovo molett");
    expect([...janela!.querySelectorAll(".lista-falta li")].map((l) => l.textContent)).toEqual(["Farinha de trigo", "Farinha de pão grossa"]);
    expect([...janela!.querySelectorAll('.lista-ingredientes li[data-falta="true"]')].map((l) => l.textContent?.trim())).toEqual(["🛒 Farinha de trigo", "🛒 Farinha de pão grossa"]);
    expect([...janela!.querySelectorAll(".passos-preparo li")].map((l) => l.textContent)).toEqual(["Empane e frite."]);
    expect(janela?.querySelector(".fonte-janela a")?.getAttribute("href")).toBe("https://exemplo.org");
    act(() => { document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" })); });
    expect(document.querySelector('[role="dialog"]')).toBeNull();
  });
  it("com a lista incompleta na base, não diz que não falta nada", () => {
    const incompleta = { ...molett, titulo: "Batata Recheada", usa: ["batata"], faltam: [], lista_completa: false, receita: "Ingredientes:\n- Purê de Batata\n\nModo de preparo:\nAsse." };
    const lugar = mostrar(comEventos([{ tipo: "blocos", blocos: blocos({ receitas: { ...comSugestoes, sugestoes: [incompleta] } }) }, { tipo: "fim", idDaResposta: null }]));
    expect(lugar.querySelector(".cartao-sugestao .falta")?.textContent).toMatch(/não separa os ingredientes/);
    act(() => { (lugar.querySelector(".cartao-sugestao") as HTMLElement).click(); });
    expect(document.querySelector('[role="dialog"] .aviso-lista')?.textContent).toMatch(/não dá para contar o que falta/);
    act(() => { (document.querySelector(".fechar-janela") as HTMLElement).click(); });
    expect(document.querySelector('[role="dialog"]')).toBeNull();
  });
});

describe("Resposta sem fonte não chega à tela", () => {
  it("mostra o texto da Mia e o aviso, não o do Miau-ricio", () => {
    const aviso = "O Miau-ricio respondeu sem citar fonte, então a resposta não foi mostrada.";
    const resposta = comEventos([
      { tipo: "texto", texto: "Não encontrei uma resposta com fonte." },
      { tipo: "blocos", blocos: blocos({ receitas: { ...receitas, fontes: [] }, aviso }) },
      { tipo: "fim", idDaResposta: null },
    ]);
    expect(mostrarReceitasComFontes(resposta.blocos)).toBe(false);
    const lugar = mostrar(resposta);
    expect(lugar.textContent).toMatch(/Não encontrei uma resposta com fonte/);
    expect(lugar.textContent).not.toMatch(/bolo de banana/);
    expect(lugar.querySelector(".aviso-mia")?.textContent).toMatch(/sem citar fonte/);
  });
});

describe("Alegação vai à verificação", () => {
  it("mostra o veredito da verificação", () => {
    const veredito = verificacaoFalsa("Ovo aumenta o colesterol?", "consumidor_geral");
    const lugar = mostrar(comEventos([{ tipo: "blocos", blocos: blocos({ agente: "mia", intencao: "verificar_alegacao", veredito }) }, { tipo: "fim", idDaResposta: null }]));
    expect(lugar.textContent).toContain(veredito.veredito.mensagem.slice(0, 40));
  });
  it("não repete o aviso da conferência, que o cartão do veredito já mostra", () => {
    const veredito = verificacaoFalsa("Ovo aumenta o colesterol?", "consumidor_geral");
    const comAviso = blocos({ agente: "mia", intencao: "verificar_alegacao", veredito, aviso: "A verificação não aprovou a análise." });
    expect(avisoParaMostrar(comAviso)).toBeNull();
    expect(mostrar(comEventos([{ tipo: "blocos", blocos: comAviso }, { tipo: "fim", idDaResposta: null }])).querySelector(".aviso-mia")).toBeNull();
  });
});

describe("Foto do recibo vai ao Recibaldo", () => {
  it("mostra a nota lida e manda a revisão com o id do documento", async () => {
    const documento = documentoFalso("O que posso cozinhar?", "imagem", "doc-9");
    const aoRevisar = vi.fn(async () => {});
    const resposta = comEventos([{ tipo: "texto", texto: documento.resposta! }, { tipo: "blocos", blocos: blocos({ agente: "recibaldo", intencao: "ler_recibo", documento, aviso: "Confira os itens marcados antes de usar estes valores." }) }, { tipo: "fim", idDaResposta: null }]);
    expect(avisoParaMostrar(resposta.blocos)).toBeNull();
    const lugar = mostrar(resposta, aoRevisar);
    expect(lugar.querySelector("#etapas-documento")).toBeNull();
    expect(lugar.querySelector("#itens-documento")).not.toBeNull();
    act(() => { (lugar.querySelector('[data-revisao-de="2"] [data-acao="confirmar"]') as HTMLElement).click(); });
    await act(async () => { (lugar.querySelector("#enviar-revisao") as HTMLElement).click(); });
    expect(aoRevisar).toHaveBeenCalledWith("doc-9", [{ indice: 2, acao: "confirmar" }]);
  });
});

describe("Anexo conferido antes do envio", () => {
  it("aceita foto e recusa PDF (até a #94), outros formatos e tamanhos", () => {
    expect(problemaDoAnexo(null)).toBeNull();
    expect(problemaDoAnexo({ name: "nota.jpg", size: 1000, type: "image/jpeg" })).toBeNull();
    expect(problemaDoAnexo({ name: "nota.pdf", size: 1000, type: "application/pdf" })).toMatch(/PDF ainda não chegou/);
    expect(problemaDoAnexo({ name: "nota.webp", size: 1000, type: "image/webp" })).toMatch(/JPEG ou PNG/);
    expect(problemaDoAnexo({ name: "nota.jpg", size: 0, type: "image/jpeg" })).toMatch(/vazio/);
    expect(problemaDoAnexo({ name: "nota.jpg", size: 11 * 1024 * 1024, type: "image/jpeg" })).toMatch(/10 MB/);
  });
});

describe("Anexar a foto arrastando para a conversa", () => {
  const foto = new File([new Uint8Array(2048)], "recibo.jpg", { type: "image/jpeg" });
  const arraste = (files: File[]) => ({ types: files.length ? ["Files"] : ["text/plain"], files, dropEffect: "none" });

  function arrastar(alvo: Element, tipo: string, dados: ReturnType<typeof arraste>) {
    const evento = new Event(tipo, { bubbles: true, cancelable: true });
    Object.defineProperty(evento, "dataTransfer", { value: dados });
    act(() => { alvo.dispatchEvent(evento); });
    return evento;
  }

  function mostrarMia() {
    // o jsdom não tem matchMedia; com movimento reduzido, os gatos vivos ficam parados
    vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener() {}, removeEventListener() {} }));
    const lugar = document.createElement("div");
    document.body.append(lugar);
    raiz = createRoot(lugar);
    act(() => raiz!.render(createElement(ProvedorDeNavegacao, null, createElement(Mia, { visivel: true }))));
    return lugar;
  }

  it("reconhece o arraste de arquivos e fica com o primeiro solto", () => {
    expect(arrastaArquivo({ types: ["Files"] })).toBe(true);
    expect(arrastaArquivo({ types: ["text/plain"] })).toBe(false);
    expect(arrastaArquivo(null)).toBe(false);
    const outra = new File(["x"], "outra.png", { type: "image/png" });
    expect(arquivoSolto({ types: ["Files"], files: [foto, outra] })).toBe(foto);
    expect(arquivoSolto({ types: ["Files"], files: [] })).toBeNull();
  });

  it("mostra o aviso durante o arraste e anexa a foto solta, como o clipe", () => {
    const lugar = mostrarMia();
    const chat = lugar.querySelector(".chat")!;
    const mensagens = lugar.querySelector("#mensagens-mia")!;
    arrastar(chat, "dragenter", arraste([foto]));
    // entrar num filho e sair do pai não tira o aviso
    arrastar(mensagens, "dragenter", arraste([foto]));
    arrastar(chat, "dragleave", arraste([foto]));
    expect(lugar.textContent).toContain(MENSAGEM_DO_ARRASTE);
    const soltar = arrastar(mensagens, "drop", arraste([foto]));
    expect(soltar.defaultPrevented).toBe(true);
    expect(lugar.textContent).not.toContain(MENSAGEM_DO_ARRASTE);
    expect(lugar.querySelector(".anexo-escolhido")?.textContent).toMatch(/recibo\.jpg/);
    expect(lugar.querySelector<HTMLInputElement>('input[name="mensagem"]')?.placeholder).toMatch(/O que quer saber da nota/);
  });

  it("recusa o arquivo solto em formato que não é foto", () => {
    const lugar = mostrarMia();
    const chat = lugar.querySelector(".chat")!;
    const texto = new File(["oi"], "notas.txt", { type: "text/plain" });
    arrastar(chat, "dragenter", arraste([texto]));
    arrastar(chat, "drop", arraste([texto]));
    expect(lugar.querySelector('[role="alert"]')?.textContent).toBeTruthy();
    expect(lugar.querySelector(".anexo-escolhido")).toBeNull();
  });

  it("um arraste de texto não mexe no anexo", () => {
    const lugar = mostrarMia();
    const chat = lugar.querySelector(".chat")!;
    const evento = arrastar(chat, "dragenter", arraste([]));
    expect(evento.defaultPrevented).toBe(false);
    expect(lugar.textContent).not.toContain(MENSAGEM_DO_ARRASTE);
  });
});

describe("Negrito em Markdown na resposta da Mia", () => {
  it("mostra **texto** em negrito, sem os asteriscos", () => {
    const resposta = comEventos([
      { tipo: "texto", texto: "**Torta de Arroz:** bata os ingredientes." },
      { tipo: "blocos", blocos: blocos({ agente: "recibaldo", intencao: "ler_recibo" }) },
      { tipo: "fim", idDaResposta: null },
    ]);
    const lugar = mostrar(resposta);
    expect(lugar.textContent).not.toMatch(/\*\*/);
    expect(lugar.querySelector(".paragrafo-resposta b")?.textContent).toBe("Torta de Arroz:");
  });
});
