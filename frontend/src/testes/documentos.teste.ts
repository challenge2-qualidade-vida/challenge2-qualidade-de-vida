// Cenários de specs/95-envio-de-documentos/cenarios.feature.
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { conferirEnvioFalso, consultaFalsa, documentoFalso, envioFalso, revisaoFalsa } from "./exemplos/documentos";
import { ResultadoDoEnvio } from "../telas/Documento";
import {
  ACEITA, AVISO_DO_PDF, MENSAGEM_DE_DEMORA, MENSAGEM_DE_REVISAO, PDF_DISPONIVEL, acoesDaRevisao, acompanharDocumento, alimentoNaTela, alimentosParaConfirmar, alternarAlimento, avisoDaEtapa,
  centavosDoTexto, etapasAlcancadas, itensDaNota, mimeDoArquivo, nomeDoMes, problemaDoEnvio, quantidade, simboloDaEtapa, terminou,
  textoDoGasto, textoDoMotivo,
  type AcaoNaRevisao, type ItemDaNota, type ResultadoDoDocumento,
} from "../util/documentos";
import { identificadorAnonimo } from "../util/identificadores";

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

interface Props { demorou?: boolean; aoRevisar?: (a: AcaoNaRevisao[]) => Promise<void>; aoTrocarFoto?: () => void }

let raiz: ReturnType<typeof createRoot> | null = null;
function mostrar(resultado: ResultadoDoDocumento, props: Props = {}) {
  const lugar = document.createElement("div");
  document.body.append(lugar);
  raiz = createRoot(lugar);
  act(() => raiz!.render(createElement(ResultadoDoEnvio, { resultado, ...props })));
  return lugar;
}
const clicar = (el: Element | null) => act(() => { (el as HTMLElement).click(); });
const clicarEsperando = (el: Element | null) => act(async () => { (el as HTMLElement).click(); });
/** Digita num campo controlado do React. */
function digitar(campo: HTMLInputElement, valor: string) {
  const definir = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
  act(() => { definir.call(campo, valor); campo.dispatchEvent(new Event("input", { bubbles: true })); });
}
afterEach(() => { if (raiz) act(() => raiz!.unmount()); raiz = null; document.body.innerHTML = ""; });

const itemDaNota = (parcial: Partial<ItemDaNota>): ItemDaNota => ({
  indice: 0, descricao: "ITEM", quantidade: "1", unidade: "UN", preco_unitario_centavos: null, valor_total_centavos: 100,
  desconto_centavos: 0, confianca: 0.99, situacao: "confirmado", motivos: [], alimento: false, ...parcial,
});

/** Nota de farmácia com um chocolate, como a leitura real devolve (#93). */
const farmacia: ResultadoDoDocumento = {
  documento_id: "doc-farmacia", tipo: "imagem", pergunta: "Quero uma receita", status: "revisao_pendente",
  tipo_de_resposta: "confirmar_alimentos",
  resposta: "Esta é uma nota fiscal de farmácia, mas identifiquei o item CHOC PRESTIGIO 33G, que pode ser usado numa receita. Confirma que quer usar?",
  nota: {
    data_emissao: null, total_centavos: 82102, desconto_documento_centavos: 18753, categoria: "farmacia", motivos: [], mecanismo: "ocr",
    itens: [
      itemDaNota({ indice: 0, descricao: "[item não alimentício]", valor_total_centavos: 19679, desconto_centavos: 3584 }),
      itemDaNota({ indice: 4, descricao: "CHOC PRESTIGIO 33G", valor_total_centavos: 239, alimento: true }),
    ],
  },
  alimentos: ["CHOC PRESTIGIO 33G"], gasto_do_mes: null, mensagem_erro: null,
};

/** Nota de mercado com um item lido errado (CENDURA), a conferir. */
const mercado: ResultadoDoDocumento = {
  documento_id: "doc-mercado", tipo: "imagem", pergunta: "O que posso cozinhar com isso e arroz?", status: "revisao_pendente",
  tipo_de_resposta: "receita", resposta: "Refogado de carne com legumes.\n\nFontes:\n- Receitas da Vovó",
  nota: {
    data_emissao: "2026-11-26", total_centavos: 3606, desconto_documento_centavos: 0, categoria: "mercado", motivos: [], mecanismo: "ocr",
    itens: [
      itemDaNota({ indice: 0, descricao: "TOMATE ITALIA XG", quantidade: "0.405", unidade: "KG", valor_total_centavos: 546, alimento: true }),
      itemDaNota({ indice: 1, descricao: "CENDURA KG", quantidade: "0.175", unidade: "KG", valor_total_centavos: 66, alimento: true, confianca: 0.62, situacao: "a_confirmar", motivos: ["confianca_baixa"] }),
    ],
  },
  alimentos: ["TOMATE ITALIA XG"], gasto_do_mes: null, mensagem_erro: null,
};

describe("Enviar uma imagem com pergunta", () => {
  it("manda a pergunta e o arquivo no mesmo envio, consulta o resultado e mostra a resposta e os itens", async () => {
    const { enviado, estados, resultado, terminou: acabou } = await enviarEAcompanhar("Quanto gastei com hortifrúti?", arquivo("nota.jpg", "image/jpeg", 2 * MB));
    expect(enviado.status).toBe(202);
    expect(enviado.resultado!.status).toBe("encaminhado");
    expect(estados.map((e) => e.status)).toEqual(["processando", "revisao_pendente"]);
    expect(acabou).toBe(true);
    expect(resultado.tipo).toBe("imagem");
    expect(resultado.resposta).toMatch(/hortifrúti/);
    const lugar = mostrar(resultado);
    expect(lugar.querySelector("#resposta-documento")?.textContent).toMatch(/R\$\s?14,70/);
    expect(lugar.querySelector("#itens-documento")?.textContent).toMatch(/R\$\s?24,90/);
    expect(lugar.querySelector('[data-etapa="lido"]')?.getAttribute("data-alcancada")).toBe("true");
  });
  it("mostra a resposta com as quebras de linha e as fontes do Miau-ricio", () => {
    const lugar = mostrar(mercado);
    expect(lugar.querySelector(".texto-resposta")?.textContent).toBe("Refogado de carne com legumes.\n\nFontes:\n- Receitas da Vovó");
  });
  it("mostra a categoria, a data e o total da nota", () => {
    const lugar = mostrar(mercado);
    expect(lugar.querySelector("#categoria-documento")?.getAttribute("data-categoria")).toBe("mercado");
    expect(lugar.querySelector("#data-documento")?.textContent).toBe("26/11/2026");
    expect(lugar.querySelector("#nota-documento")?.textContent).toMatch(/R\$\s?36,06/);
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
  it("destaca só os itens que a API marcou, com o motivo em linguagem simples", () => {
    const lido = documentoFalso("Quanto gastei?", "imagem");
    const lugar = mostrar(lido);
    const marcados = [...lugar.querySelectorAll('tr[data-revisar="true"]')];
    expect(marcados).toHaveLength(1);
    expect(marcados[0].textContent).toMatch(/BANANA PRATA KG.*conferir.*leitura com pouca confiança/);
    expect(lugar.querySelectorAll('tr[data-revisar="false"]')[0].textContent).not.toMatch(/conferir/);
    expect(avisoDaEtapa(lido)).toBe(MENSAGEM_DE_REVISAO);
  });
  it("tem um texto para cada motivo da API", () => {
    expect(textoDoMotivo("soma_nao_fecha")).toBe("a soma dos itens não bate com o total");
    expect(textoDoMotivo("valor_incoerente")).toMatch(/quantidade × preço/);
    expect(textoDoMotivo("leituras_divergentes")).toMatch(/duas leituras/);
    expect(textoDoMotivo("campo_nao_lido")).toMatch(/não foi lido/);
  });
  it("mostra os problemas da nota inteira", () => {
    const lugar = mostrar({ ...mercado, nota: { ...mercado.nota!, motivos: ["soma_nao_fecha"] } });
    expect(lugar.querySelector("#motivos-documento")?.textContent).toMatch(/a soma dos itens não bate com o total/);
  });
  it("esconde os itens removidos na revisão", () => {
    const comRemovido = { ...mercado, nota: { ...mercado.nota!, itens: [...mercado.nota!.itens, itemDaNota({ indice: 2, descricao: "SACOLA", situacao: "removido" })] } };
    expect(itensDaNota(comRemovido).map((i) => i.descricao)).toEqual(["TOMATE ITALIA XG", "CENDURA KG"]);
  });
});

describe("Estado do processamento", () => {
  it("na etapa encaminhado, não diz que a extração foi concluída", () => {
    const resultado: ResultadoDoDocumento = { documento_id: "doc-1", tipo: "imagem", pergunta: "Quanto gastei?", status: "encaminhado", resposta: null, nota: null };
    expect(avisoDaEtapa(resultado)).toMatch(/encaminhado para leitura/);
    // Durante a leitura, o aviso já diz que pode levar até um minuto (#96).
    expect(avisoDaEtapa({ ...resultado, status: "processando" })).toMatch(/até um minuto/);
    const lugar = mostrar(resultado);
    expect(lugar.querySelector('[data-etapa="encaminhado"]')?.getAttribute("data-alcancada")).toBe("true");
    expect(lugar.querySelector('[data-etapa="lido"]')?.getAttribute("data-alcancada")).toBe("false");
    expect(lugar.querySelector("#resposta-documento")).toBeNull();
    expect(lugar.querySelector("#itens-documento")).toBeNull();
  });
  it("termina em qualquer status final da #93", () => {
    for (const status of ["concluido", "revisao_pendente", "foto_ilegivel", "falhou"] as const) expect(terminou(status)).toBe(true);
    expect(terminou("processando")).toBe(false);
    expect(etapasAlcancadas("concluido")).toEqual(["recebido", "validado", "encaminhado", "processando", "lido"]);
  });
});

describe("Leitura que falhou", () => {
  const falhou: ResultadoDoDocumento = {
    documento_id: "doc-2", tipo: "pdf", pergunta: "Quanto gastei?", status: "falhou", resposta: null, nota: null,
    mensagem_erro: "Não foi possível processar o documento enviado.",
  };
  it("mostra a mensagem da API e não diz que a extração foi concluída", () => {
    const lugar = mostrar(falhou);
    expect(lugar.querySelector("#aviso-etapa")?.textContent).toBe("Não foi possível processar o documento enviado.");
    expect(lugar.querySelector("#aviso-etapa")?.getAttribute("role")).toBe("alert");
    expect(lugar.querySelector('[data-etapa="lido"]')?.getAttribute("data-alcancada")).toBe("false");
    expect(lugar.querySelector("#resposta-documento")).toBeNull();
  });
  it("marca só as etapas que o POST confirmou", () => {
    expect(etapasAlcancadas("falhou")).toEqual(["recebido", "validado", "encaminhado"]);
  });
  it("na foto ilegível a última etapa ganha ⚠️, não ✅", () => {
    expect(simboloDaEtapa("lido", "foto_ilegivel")).toBe("⚠️");
    expect(simboloDaEtapa("processando", "foto_ilegivel")).toBe("✅");
    expect(simboloDaEtapa("lido", "concluido")).toBe("✅");
    expect(simboloDaEtapa("lido", "falhou")).toBe("⏳");
  });
  it("para de consultar quando a API diz que falhou", async () => {
    const consultar = vi.fn(async () => falhou);
    const fim = await acompanharDocumento({ ...falhou, status: "encaminhado", mensagem_erro: undefined }, { consultar, aoAtualizar: () => {}, esperar: async () => {} });
    expect(consultar).toHaveBeenCalledTimes(1);
    expect(fim).toEqual({ resultado: falhou, terminou: true });
  });
});

describe("Foto ilegível", () => {
  const ilegivel: ResultadoDoDocumento = {
    documento_id: "doc-5", tipo: "imagem", pergunta: "Quanto gastei?", status: "foto_ilegivel", tipo_de_resposta: "foto_ilegivel",
    resposta: "Não consegui ler a foto com segurança. Envie outra foto, com a nota inteira, reta, bem iluminada e sem tremer.",
    nota: null, alimentos: [], gasto_do_mes: null, mensagem_erro: null,
  };
  it("mostra o pedido de outra foto como alerta, sem itens, e o botão para trocar a foto", () => {
    const trocar = vi.fn();
    const lugar = mostrar(ilegivel, { aoTrocarFoto: trocar });
    expect(lugar.querySelector("#aviso-etapa")?.textContent).toMatch(/Envie outra foto/);
    expect(lugar.querySelector("#aviso-etapa")?.getAttribute("role")).toBe("alert");
    expect(lugar.querySelector("#itens-documento")).toBeNull();
    expect(lugar.querySelector("#resposta-documento")).toBeNull();
    clicar(lugar.querySelector("#trocar-foto"));
    expect(trocar).toHaveBeenCalledOnce();
  });
  it("para de consultar na foto ilegível", async () => {
    const consultar = vi.fn(async () => ilegivel);
    const fim = await acompanharDocumento({ ...ilegivel, status: "processando" }, { consultar, aoAtualizar: () => {}, esperar: async () => {} });
    expect(consultar).toHaveBeenCalledTimes(1);
    expect(fim.terminou).toBe(true);
  });
});

describe("Leitura que demora", () => {
  it("para depois das 80 tentativas e avisa que está demorando", async () => {
    const parado: ResultadoDoDocumento = { documento_id: "doc-3", tipo: "imagem", pergunta: "Quanto gastei?", status: "processando", resposta: null, nota: null };
    const consultar = vi.fn(async () => parado);
    const fim = await acompanharDocumento(parado, { consultar, aoAtualizar: () => {}, esperar: async () => {} });
    expect(consultar).toHaveBeenCalledTimes(80);
    expect(fim.terminou).toBe(false);
    const lugar = mostrar(fim.resultado, { demorou: true });
    expect(lugar.querySelector("#aviso-etapa")?.textContent).toBe(MENSAGEM_DE_DEMORA);
  });
  it("para de consultar quando a pessoa envia outro documento", async () => {
    const parado: ResultadoDoDocumento = { documento_id: "doc-4", tipo: "imagem", pergunta: "Quanto gastei?", status: "encaminhado", resposta: null, nota: null };
    const consultar = vi.fn(async () => parado);
    await acompanharDocumento(parado, { consultar, aoAtualizar: () => {}, esperar: async () => {}, cancelado: () => true });
    expect(consultar).not.toHaveBeenCalled();
  });
});

describe("Item sem quantidade ou valor", () => {
  it("mostra um traço no lugar do que a API não leu", () => {
    const item = itemDaNota({ descricao: "ITEM ILEGIVEL", quantidade: null, unidade: null, valor_total_centavos: null, situacao: "a_confirmar", motivos: ["campo_nao_lido"] });
    expect(quantidade(item)).toBe("—");
    expect(quantidade({ quantidade: "2", unidade: null })).toBe("2");
    expect(quantidade({ quantidade: "0.606", unidade: "KG" })).toBe("0,606 KG");
    expect(quantidade({ quantidade: "1.000", unidade: "UN" })).toBe("1 UN");
    const lugar = mostrar({ ...mercado, nota: { ...mercado.nota!, itens: [item] } });
    expect(lugar.querySelector('tr[data-revisar="true"]')?.textContent).toMatch(/ITEM ILEGIVEL——⚠️ conferir/);
  });
});

describe("Revisar um item lido errado", () => {
  it("corrige a descrição e manda a ação corrigir para esse item", async () => {
    const aoRevisar = vi.fn(async () => {});
    const lugar = mostrar(mercado, { aoRevisar });
    expect(lugar.querySelector("#enviar-revisao")).toBeNull();
    clicar(lugar.querySelector('[data-revisao-de="1"] [data-acao="corrigir"]'));
    const campo = lugar.querySelector<HTMLInputElement>('input[name="descricao-1"]')!;
    expect(campo.value).toBe("CENDURA KG");
    digitar(campo, "CENOURA KG");
    await clicarEsperando(lugar.querySelector("#enviar-revisao"));
    expect(aoRevisar).toHaveBeenCalledWith([{ indice: 1, acao: "corrigir", descricao: "CENOURA KG" }]);
  });
  it("edita um item lido com confiança alta, que não estava para conferir", async () => {
    const aoRevisar = vi.fn(async () => {});
    const lugar = mostrar(mercado, { aoRevisar });
    const confirmado = lugar.querySelector('tr[data-revisar="false"][data-indice="0"]')!;
    expect(lugar.querySelector('[data-revisao-de="0"]')).toBeNull();
    clicar(confirmado.querySelector('[data-acao="editar"]'));
    // o item confirmado abre só os campos da correção, sem "Está certo" e "Remover"
    expect(lugar.querySelector('[data-revisao-de="0"] [data-acao="confirmar"]')).toBeNull();
    digitar(lugar.querySelector<HTMLInputElement>('input[name="valor-0"]')!, "6,10");
    await clicarEsperando(lugar.querySelector("#enviar-revisao"));
    expect(aoRevisar).toHaveBeenCalledWith([{ indice: 0, acao: "corrigir", descricao: "TOMATE ITALIA XG", valor_total_centavos: 610 }]);
  });
  it("sem a revisão (ex.: só leitura), o item confirmado não mostra Editar", () => {
    const lugar = mostrar(mercado);
    expect(lugar.querySelector('[data-acao="editar"]')).toBeNull();
  });
  it("mostra o erro da API quando a revisão falha", async () => {
    const lugar = mostrar(mercado, { aoRevisar: async () => { throw new Error("Este documento não tem uma nota lida para revisar."); } });
    clicar(lugar.querySelector('[data-revisao-de="1"] [data-acao="confirmar"]'));
    await clicarEsperando(lugar.querySelector("#enviar-revisao"));
    expect(lugar.querySelector("#erro-revisao")?.textContent).toMatch(/não tem uma nota lida/);
  });
  it("monta o corpo da revisão a partir das decisões da tela", () => {
    expect(acoesDaRevisao({
      1: { acao: "corrigir", descricao: " CENOURA KG ", valor: "0,66" },
      2: { acao: "remover" },
      3: { acao: "confirmar" },
    })).toEqual({ acoes: [
      { indice: 1, acao: "corrigir", descricao: "CENOURA KG", valor_total_centavos: 66 },
      { indice: 2, acao: "remover" },
      { indice: 3, acao: "confirmar" },
    ] });
    expect(acoesDaRevisao({})).toEqual({ erro: "Marque o que fazer com pelo menos um item." });
    expect(acoesDaRevisao({ 1: { acao: "corrigir", descricao: "X", valor: "abc" } })).toEqual({ erro: 'O valor "abc" não é um valor em reais.' });
    expect(acoesDaRevisao({ 1: { acao: "corrigir", descricao: " ", valor: "" } })).toEqual({ erro: "Preencha a descrição ou o valor do item corrigido." });
  });
  it("lê o valor em reais sem passar por número quebrado", () => {
    expect(centavosDoTexto("0,66")).toBe(66);
    expect(centavosDoTexto("R$ 1.234,56")).toBe(123456);
    expect(centavosDoTexto("12.5")).toBe(1250);
    expect(centavosDoTexto("21")).toBe(2100);
    expect(centavosDoTexto("1,234")).toBeNull();
  });
  it("a revisão falsa fecha a nota e devolve o gasto", async () => {
    const { resultado } = await enviarEAcompanhar("Quanto gastei?", arquivo("nota.jpg", "image/jpeg", MB));
    const revisado = revisaoFalsa(resultado.documento_id, { itens: [{ indice: 2, acao: "corrigir", descricao: "BANANA PRATA" }] });
    expect(revisado).toMatchObject({ status: "concluido", gasto_do_mes: { acumulado_centavos: 5558 } });
    expect(revisaoFalsa(resultado.documento_id, { itens: [{ indice: 9, acao: "confirmar" }] })).toMatchObject({ status: 400 });
    expect(revisaoFalsa("nao-existe", { itens: [{ indice: 0, acao: "confirmar" }] })).toMatchObject({ status: 404 });
  });
});

describe("Nota de farmácia com alimento", () => {
  it("pergunta se o alimento vai para a receita e confirma pela revisão", async () => {
    expect(alimentosParaConfirmar(farmacia).map((i) => i.indice)).toEqual([4]);
    const aoRevisar = vi.fn(async () => {});
    const lugar = mostrar(farmacia, { aoRevisar });
    expect(lugar.querySelector("#categoria-documento")?.getAttribute("data-categoria")).toBe("farmacia");
    expect(lugar.querySelector("#confirmar-alimentos")?.textContent).toMatch(/CHOC PRESTIGIO 33G/);
    await clicarEsperando(lugar.querySelector("#usar-alimentos"));
    expect(aoRevisar).toHaveBeenCalledWith([{ indice: 4, acao: "confirmar" }]);
  });
  it("com \"Não\", mantém a resposta e esconde a pergunta", () => {
    const lugar = mostrar(farmacia, { aoRevisar: async () => {} });
    clicar(lugar.querySelector("#nao-usar-alimentos"));
    expect(lugar.querySelector("#confirmar-alimentos")).toBeNull();
    expect(lugar.querySelector("#resposta-documento")?.textContent).toMatch(/Confirma que quer usar/);
  });
  it("não pergunta nada numa nota de mercado", () => {
    expect(alimentosParaConfirmar(mercado)).toEqual([]);
  });
});

describe("Gasto do mês", () => {
  const gasto = { mes: "2026-11", categoria: "mercado" as const, valor_da_nota_centavos: 3606, acumulado_centavos: 7212, mes_presumido: false };
  it("mostra o acumulado do mês e o valor da nota, como a API mandou", () => {
    const lugar = mostrar({ ...mercado, status: "concluido", gasto_do_mes: gasto });
    expect(lugar.querySelector("#gasto-documento")?.textContent).toMatch(/Gasto com mercado em novembro de 2026: R\$\s?72,12/);
    expect(lugar.querySelector("#gasto-documento")?.textContent).toMatch(/Esta nota: R\$\s?36,06/);
  });
  it("avisa quando o mês é o do envio", () => {
    expect(textoDoGasto({ ...gasto, categoria: "farmacia", mes_presumido: true }).detalhe).toMatch(/vale o mês do envio/);
    expect(textoDoGasto({ ...gasto, categoria: "farmacia" }).titulo).toMatch(/^Gasto com farmácia/);
    expect(nomeDoMes("2026-03")).toBe("março de 2026");
  });
  it("não mostra o gasto enquanto a nota tem pendências", () => {
    expect(mostrar(mercado).querySelector("#gasto-documento")).toBeNull();
  });
});

describe("Identificador anônimo no envio", () => {
  it("guarda um UUID v4 no navegador e reaproveita nas próximas visitas", () => {
    const guardado = new Map<string, string>();
    const armazenamento = { getItem: (c: string) => guardado.get(c) ?? null, setItem: (c: string, v: string) => void guardado.set(c, v) };
    const primeiro = identificadorAnonimo(armazenamento, () => "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c");
    expect(primeiro).toBe("3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c");
    expect(identificadorAnonimo(armazenamento, () => "outro")).toBe(primeiro);
  });
});

describe("Erros conferidos antes do envio", () => {
  const nota = { name: "nota.jpg", size: 2 * MB, type: "image/jpeg" };
  it.each([
    ["a pergunta vazia", "  ", nota, "Escreva uma pergunta sobre o documento."],
    ["nenhum arquivo escolhido", "Quanto gastei?", null, "Escolha a foto da nota."],
    ["um arquivo planilha.xlsx", "Quanto gastei?", { name: "planilha.xlsx", size: 1000, type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }, "Envie uma imagem (JPEG ou PNG)."],
    ["um PDF, que o worker ainda não lê (#94)", "Quanto gastei?", { name: "nota.pdf", size: 1000, type: "application/pdf" }, AVISO_DO_PDF],
    ["um arquivo vazio", "Quanto gastei?", { ...nota, size: 0 }, "O arquivo está vazio."],
    ["uma imagem de 11 MB", "Quanto gastei?", { ...nota, size: 11 * MB }, "O arquivo pode ter até 10 MB."],
  ])("%s", (_situacao, pergunta, doc, aviso) => {
    expect(problemaDoEnvio(pergunta, doc)).toBe(aviso);
  });
  it("aceita imagem de até 10 MB, mesmo sem o tipo informado pelo navegador", () => {
    expect(problemaDoEnvio("Quanto gastei?", nota)).toBeNull();
    expect(problemaDoEnvio("Quanto gastei?", { name: "nota.PNG", size: 10 * MB, type: "" })).toBeNull();
  });
  it("recusa o PDF pela extensão, mesmo sem o tipo do navegador, enquanto a #94 não entra", () => {
    expect(PDF_DISPONIVEL).toBe(false);
    expect(problemaDoEnvio("Quanto gastei?", { name: "nota.PDF", size: MB, type: "" })).toBe(AVISO_DO_PDF);
    expect(ACEITA).not.toMatch(/pdf/);
  });
  it("recusa WebP, que a API não aceita", () => {
    expect(problemaDoEnvio("Quanto gastei?", { name: "nota.webp", size: MB, type: "image/webp" })).toBe("Envie uma imagem (JPEG ou PNG).");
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

// specs/186-receitas-e-recibos: a pessoa marca ou desmarca um item como alimento na revisão.
describe("marcar alimento na revisão", () => {
  const melao = { indice: 0, descricao: "MELAO VALENCIANO KG", alimento: false } as ItemDaNota;
  const banana = { indice: 1, descricao: "BANANA KG", alimento: true } as ItemDaNota;

  it("marca um item que a leitura não reconheceu e manda a marcação na revisão", () => {
    const decisao = alternarAlimento(melao);
    expect(decisao).toEqual({ acao: "confirmar", alimento: true });
    expect(alimentoNaTela(melao, decisao!)).toBe(true);
    expect(acoesDaRevisao({ 0: decisao! })).toEqual({ acoes: [{ indice: 0, acao: "confirmar", alimento: true }] });
  });

  it("desmarca um alimento e, tocando de novo, desfaz a decisão", () => {
    const decisao = alternarAlimento(banana);
    expect(decisao).toEqual({ acao: "confirmar", alimento: false });
    expect(alternarAlimento(banana, decisao!)).toBeNull();
  });

  it("junta a marcação com a correção do item", () => {
    const corrigindo = { acao: "corrigir" as const, descricao: "MELAO", valor: "" };
    const decisao = alternarAlimento(melao, corrigindo);
    expect(acoesDaRevisao({ 0: decisao! })).toEqual({ acoes: [{ indice: 0, acao: "corrigir", descricao: "MELAO", alimento: true }] });
  });
});
