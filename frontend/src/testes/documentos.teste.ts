// Cenários de specs/95-envio-de-documentos/cenarios.feature.
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { conferirEnvioFalso, consultaFalsa, documentoFalso, envioFalso } from "../api/dados-falsos/documentos";
import { ResultadoDoEnvio } from "../telas/Documento";
import {
  MENSAGEM_DE_DEMORA, acompanharDocumento, avisoDaEtapa, etapasAlcancadas, mimeDoArquivo, problemaDoEnvio, quantidade,
  type ResultadoDoDocumento,
} from "../util/documentos";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const MB = 1024 * 1024;
const arquivo = (nome: string, tipo: string, bytes: number) => new File([new Uint8Array(bytes)], nome, { type: tipo });

/** O que a rota falsa faz com os campos do multipart (o Request do Node não lê o FormData do jsdom). */
function enviar(pergunta: string | null, doc: File | null) {
  const conferido = conferirEnvioFalso(pergunta, doc);
  if (!("tipo" in conferido)) return { status: conferido.status, detail: conferido.detail, resultado: null };
  return { status: 202, detail: null, resultado: envioFalso(pergunta ?? "", conferido.tipo) };
}

/** Envia e consulta a rota falsa até a leitura terminar, sem esperar de verdade. */
async function enviarEAcompanhar(pergunta: string, doc: File) {
  const enviado = enviar(pergunta, doc);
  const estados: ResultadoDoDocumento[] = [];
  const fim = await acompanharDocumento(enviado.resultado!, {
    consultar: async (id) => consultaFalsa(id)!,
    aoAtualizar: (r) => estados.push(r),
    esperar: async () => {},
  });
  return { enviado, estados, ...fim };
}

let raiz: ReturnType<typeof createRoot> | null = null;
function mostrar(resultado: ResultadoDoDocumento) {
  const lugar = document.createElement("div");
  document.body.append(lugar);
  raiz = createRoot(lugar);
  act(() => raiz!.render(createElement(ResultadoDoEnvio, { resultado })));
  return lugar;
}
afterEach(() => { if (raiz) act(() => raiz!.unmount()); raiz = null; document.body.innerHTML = ""; });

describe("Enviar uma imagem com pergunta", () => {
  it("manda a pergunta e o arquivo no mesmo envio, consulta o resultado e mostra a resposta e os itens", async () => {
    const { enviado, estados, resultado, terminou } = await enviarEAcompanhar("Quanto gastei com hortifrúti?", arquivo("nota.jpg", "image/jpeg", 2 * MB));
    expect(enviado.status).toBe(202);
    expect(enviado.resultado!.status).toBe("encaminhado");
    expect(estados.map((e) => e.status)).toEqual(["processando", "extraido"]);
    expect(terminou).toBe(true);
    expect(resultado.tipo).toBe("imagem");
    expect(resultado.status).toBe("extraido");
    expect(resultado.resposta).toMatch(/hortifrúti/);
    const lugar = mostrar(resultado);
    expect(lugar.querySelector("#resposta-documento")?.textContent).toMatch(/R\$\s?14,70/);
    expect(lugar.querySelector("#itens-documento")?.textContent).toMatch(/R\$\s?24,90/);
  });
});

describe("Enviar um PDF com pergunta", () => {
  it("lê o PDF e responde", async () => {
    const { resultado } = await enviarEAcompanhar("Qual foi o item mais caro?", arquivo("nota.pdf", "application/pdf", MB));
    expect(resultado.tipo).toBe("pdf");
    expect(resultado.resposta).toMatch(/mais caro/);
  });
});

describe("Item com confiança baixa aparece para conferir", () => {
  it("destaca só os itens que a API marcou", () => {
    const lugar = mostrar(documentoFalso("Quanto gastei?", "imagem"));
    const marcados = [...lugar.querySelectorAll('tr[data-revisar="true"]')];
    expect(marcados).toHaveLength(1);
    expect(marcados[0].textContent).toMatch(/BANANA PRATA KG.*conferir/);
    expect(lugar.querySelectorAll('tr[data-revisar="false"]')[0].textContent).not.toMatch(/conferir/);
  });
});

describe("Estado do processamento", () => {
  it("na etapa encaminhado, não diz que a extração foi concluída", () => {
    const resultado: ResultadoDoDocumento = { documento_id: "doc-1", tipo: "imagem", pergunta: "Quanto gastei?", status: "encaminhado", resposta: null, itens: null };
    expect(avisoDaEtapa(resultado)).toMatch(/encaminhado para leitura/);
    const lugar = mostrar(resultado);
    expect(lugar.querySelector('[data-etapa="encaminhado"]')?.getAttribute("data-alcancada")).toBe("true");
    expect(lugar.querySelector('[data-etapa="extraido"]')?.getAttribute("data-alcancada")).toBe("false");
    expect(lugar.querySelector("#resposta-documento")).toBeNull();
    expect(lugar.querySelector("#itens-documento")).toBeNull();
  });
});

describe("Leitura que falhou", () => {
  const falhou: ResultadoDoDocumento = {
    documento_id: "doc-2", tipo: "pdf", pergunta: "Quanto gastei?", status: "falhou", resposta: null, itens: null,
    mensagem_erro: "Não foi possível processar o documento enviado.",
  };
  it("mostra a mensagem da API e não diz que a extração foi concluída", () => {
    const lugar = mostrar(falhou);
    expect(lugar.querySelector("#aviso-etapa")?.textContent).toBe("Não foi possível processar o documento enviado.");
    expect(lugar.querySelector("#aviso-etapa")?.getAttribute("role")).toBe("alert");
    expect(lugar.querySelector('[data-etapa="extraido"]')?.getAttribute("data-alcancada")).toBe("false");
    expect(lugar.querySelector("#resposta-documento")).toBeNull();
  });
  it("marca só as etapas que o POST confirmou", () => {
    expect(etapasAlcancadas("falhou")).toEqual(["recebido", "validado", "encaminhado"]);
  });
  it("para de consultar quando a API diz que falhou", async () => {
    const consultar = vi.fn(async () => falhou);
    const fim = await acompanharDocumento({ ...falhou, status: "encaminhado", mensagem_erro: undefined }, { consultar, aoAtualizar: () => {}, esperar: async () => {} });
    expect(consultar).toHaveBeenCalledTimes(1);
    expect(fim).toEqual({ resultado: falhou, terminou: true });
  });
});

describe("Leitura que demora", () => {
  it("para depois das tentativas e avisa que está demorando", async () => {
    const parado: ResultadoDoDocumento = { documento_id: "doc-3", tipo: "imagem", pergunta: "Quanto gastei?", status: "processando", resposta: null, itens: null };
    const consultar = vi.fn(async () => parado);
    const fim = await acompanharDocumento(parado, { consultar, aoAtualizar: () => {}, esperar: async () => {}, tentativas: 3 });
    expect(consultar).toHaveBeenCalledTimes(3);
    expect(fim.terminou).toBe(false);
    const lugar = document.createElement("div");
    document.body.append(lugar);
    raiz = createRoot(lugar);
    act(() => raiz!.render(createElement(ResultadoDoEnvio, { resultado: fim.resultado, demorou: true })));
    expect(lugar.querySelector("#aviso-etapa")?.textContent).toBe(MENSAGEM_DE_DEMORA);
  });
  it("para de consultar quando a pessoa envia outro documento", async () => {
    const parado: ResultadoDoDocumento = { documento_id: "doc-4", tipo: "imagem", pergunta: "Quanto gastei?", status: "encaminhado", resposta: null, itens: null };
    const consultar = vi.fn(async () => parado);
    await acompanharDocumento(parado, { consultar, aoAtualizar: () => {}, esperar: async () => {}, cancelado: () => true });
    expect(consultar).not.toHaveBeenCalled();
  });
});

describe("Item sem quantidade ou valor", () => {
  it("mostra um traço no lugar do que a API não leu", () => {
    const item = { descricao: "ITEM ILEGIVEL", quantidade: null, unidade: null, valor_total: null, confianca: 0.4, revisar: true };
    expect(quantidade(item)).toBe("—");
    expect(quantidade({ ...item, quantidade: 2 })).toBe("2");
    const lugar = mostrar({ ...documentoFalso("Quanto gastei?", "imagem"), itens: [item] });
    expect(lugar.querySelector('tr[data-revisar="true"]')?.textContent).toMatch(/ITEM ILEGIVEL—— ?⚠️ conferir/);
  });
});

describe("Erros conferidos antes do envio", () => {
  const nota = { name: "nota.jpg", size: 2 * MB, type: "image/jpeg" };
  it.each([
    ["a pergunta vazia", "  ", nota, "Escreva uma pergunta sobre o documento."],
    ["nenhum arquivo escolhido", "Quanto gastei?", null, "Escolha uma imagem ou um PDF."],
    ["um arquivo planilha.xlsx", "Quanto gastei?", { name: "planilha.xlsx", size: 1000, type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }, "Envie uma imagem (JPEG ou PNG) ou um PDF."],
    ["um arquivo vazio", "Quanto gastei?", { ...nota, size: 0 }, "O arquivo está vazio."],
    ["uma imagem de 11 MB", "Quanto gastei?", { ...nota, size: 11 * MB }, "O arquivo pode ter até 10 MB."],
  ])("%s", (_situacao, pergunta, doc, aviso) => {
    expect(problemaDoEnvio(pergunta, doc)).toBe(aviso);
  });
  it("aceita imagem ou PDF de até 10 MB, mesmo sem o tipo informado pelo navegador", () => {
    expect(problemaDoEnvio("Quanto gastei?", nota)).toBeNull();
    expect(problemaDoEnvio("Quanto gastei?", { name: "nota.PDF", size: 10 * MB, type: "" })).toBeNull();
  });
  it("recusa WebP, que a API não aceita", () => {
    expect(problemaDoEnvio("Quanto gastei?", { name: "nota.webp", size: MB, type: "image/webp" })).toBe("Envie uma imagem (JPEG ou PNG) ou um PDF.");
  });
  it("sem o tipo do navegador, envia o MIME da extensão, que a API confere", () => {
    expect(mimeDoArquivo({ name: "nota.JPG", size: MB, type: "" })).toBe("image/jpeg");
    expect(mimeDoArquivo({ name: "nota.pdf", size: MB, type: "" })).toBe("application/pdf");
  });
});

describe("Erro da API", () => {
  it("responde 415 com a mensagem de formato não suportado", () => {
    const resposta = enviar("Quanto gastei?", arquivo("planilha.xlsx", "application/vnd.ms-excel", 1000));
    expect(resposta.status).toBe(415);
    expect(resposta.detail).toMatch(/Formato de arquivo não suportado/);
  });
  it("recusa arquivo acima de 10 MB com 413", () => {
    const resposta = enviar("Quanto gastei?", arquivo("grande.png", "image/png", 10 * MB + 1));
    expect(resposta.status).toBe(413);
  });
  it("recusa arquivo vazio com 422, como a #92", () => {
    expect(enviar("Quanto gastei?", arquivo("vazio.png", "image/png", 0)).status).toBe(422);
  });
});

describe("Tela desligada por padrão", () => {
  afterEach(() => { vi.unstubAllEnvs(); vi.resetModules(); });
  const ligada = async (valor: string) => {
    vi.stubEnv("VITE_FUNCIONALIDADES", valor);
    vi.resetModules();
    const { funcionalidadeLigada } = await import("../funcionalidades");
    return funcionalidadeLigada("documentos");
  };
  it("fica desligada sem a flag e com \"todas\", e liga pelo nome", async () => {
    expect(await ligada("")).toBe(false);
    expect(await ligada("todas")).toBe(false);
    expect(await ligada("todas,documentos")).toBe(true);
  });
});

describe("Nota de exemplo para o primeiro uso", () => {
  it("a pergunta de exemplo é aceita e responde sobre hortifrúti", async () => {
    const { PERGUNTA_DE_EXEMPLO } = await import("../util/nota-de-exemplo");
    expect(problemaDoEnvio(PERGUNTA_DE_EXEMPLO, { name: "nota-de-exemplo.png", size: 20_000, type: "image/png" })).toBeNull();
    expect(documentoFalso(PERGUNTA_DE_EXEMPLO, "imagem").resposta).toMatch(/hortifrúti/);
  });
});
