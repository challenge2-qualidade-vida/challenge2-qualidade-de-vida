// "Baixar imagem" da receita (spec 186): o navegador desenha a receita num canvas e entrega um
// PNG, que no celular vai direto para o compartilhamento do sistema. Nada é calculado aqui: o
// que falta e a fonte vêm da API (RN01, RN10). Sem biblioteca nova: só o canvas do navegador.
import { falta, secoesDaReceita, type SugestaoDeReceita } from "./receitas";

export const LARGURA_DA_IMAGEM = 1080;
const MARGEM = 72;
const ALTURA_MAXIMA = 8000;

// A imagem é a mesma no tema claro e no escuro: fundo creme, texto marrom.
const CORES = { fundo: "#fbf3d7", cartao: "#fffdf7", texto: "#3c332a", suave: "#76675e", marca: "#6b5614", verde: "#55703a", falta: "#9a4a12" };
const FONTE = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";

type Estilo = { tamanho: number; peso?: number; cor: string; antes?: number };
const ESTILOS = {
  marca: { tamanho: 30, peso: 700, cor: CORES.marca },
  titulo: { tamanho: 58, peso: 800, cor: CORES.texto, antes: 18 },
  secao: { tamanho: 40, peso: 800, cor: CORES.marca, antes: 40 },
  corpo: { tamanho: 34, cor: CORES.texto, antes: 8 },
  falta: { tamanho: 34, peso: 700, cor: CORES.falta, antes: 8 },
  tem: { tamanho: 34, peso: 700, cor: CORES.verde, antes: 8 },
  nota: { tamanho: 26, cor: CORES.suave, antes: 10 },
} satisfies Record<string, Estilo>;
export type TipoDeLinha = keyof typeof ESTILOS;

export interface LinhaDaImagem { tipo: TipoDeLinha; texto: string }

const fonteDo = (e: Estilo) => `${e.peso ?? 400} ${e.tamanho}px ${FONTE}`;
const alturaDaLinha = (e: Estilo) => Math.round(e.tamanho * 1.35);

/** Quebra o texto em linhas que cabem na largura, palavra por palavra. */
export function quebrarLinhas(texto: string, largura: number, medir: (t: string) => number): string[] {
  const linhas: string[] = [];
  for (const paragrafo of texto.split("\n")) {
    let atual = "";
    for (const palavra of paragrafo.split(/\s+/).filter(Boolean)) {
      const tentativa = atual ? `${atual} ${palavra}` : palavra;
      if (atual && medir(tentativa) > largura) {
        linhas.push(atual);
        atual = palavra;
      } else atual = tentativa;
    }
    if (atual) linhas.push(atual);
  }
  return linhas;
}

/** O conteúdo da imagem, na ordem, antes da quebra de linhas. */
export function conteudoDaImagem(sugestao: SugestaoDeReceita, data = new Date()): LinhaDaImagem[] {
  const { ingredientes, preparo } = secoesDaReceita(sugestao.receita ?? "");
  const linhas: LinhaDaImagem[] = [
    { tipo: "marca", texto: `EconoMIA · receita do Miau-ricio · ${data.toLocaleDateString("pt-BR")}` },
    { tipo: "titulo", texto: sugestao.titulo },
  ];
  if (sugestao.comparada !== false && sugestao.lista_completa && sugestao.faltam.length) {
    linhas.push({ tipo: "falta", texto: `🛒 Falta: ${sugestao.faltam.join(", ")}` });
  } else if (sugestao.comparada !== false && sugestao.lista_completa && sugestao.usa.length) {
    linhas.push({ tipo: "tem", texto: "✅ Você tem todos os ingredientes" });
  }
  if (ingredientes.length) {
    linhas.push({ tipo: "secao", texto: "Ingredientes" });
    for (const i of ingredientes) {
      const faltando = sugestao.comparada !== false && falta(i, sugestao.faltam);
      linhas.push({ tipo: faltando ? "falta" : "corpo", texto: `${faltando ? "🛒" : "•"} ${i}` });
    }
  }
  if (preparo) {
    linhas.push({ tipo: "secao", texto: "Modo de preparo" });
    linhas.push({ tipo: "corpo", texto: preparo });
  }
  const fonte = sugestao.url ? sugestao.fonte.replace(` ${sugestao.url}`, "") : sugestao.fonte;
  linhas.push({ tipo: "secao", texto: "Fonte" });
  linhas.push({ tipo: "nota", texto: sugestao.url ? `${fonte} · ${sugestao.url}` : fonte });
  linhas.push({ tipo: "nota", texto: "Orientação para alimentação equilibrada da população geral; não substitui nutricionista." });
  return linhas;
}

/** Nome do arquivo a partir do título, sem acento nem símbolo. */
export function nomeDaImagem(titulo: string): string {
  const limpo = titulo.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60);
  return `receita-${limpo || "economia"}.png`;
}

/** Desenha a receita num canvas novo, com a altura do conteúdo. */
export function desenharReceita(sugestao: SugestaoDeReceita, documento: Document = document): HTMLCanvasElement {
  const canvas = documento.createElement("canvas");
  const contexto = canvas.getContext("2d");
  if (!contexto) throw new Error("O navegador não desenha imagens (canvas).");
  const largura = LARGURA_DA_IMAGEM - 2 * MARGEM;
  const linhas = conteudoDaImagem(sugestao).flatMap(({ tipo, texto }) => {
    const estilo: Estilo = ESTILOS[tipo];
    contexto.font = fonteDo(estilo);
    return quebrarLinhas(texto, largura, (t) => contexto.measureText(t).width).map((t, i) => ({ estilo, texto: t, primeira: i === 0 }));
  });
  const altura = Math.min(ALTURA_MAXIMA, linhas.reduce((y, l) => y + (l.primeira ? l.estilo.antes ?? 0 : 0) + alturaDaLinha(l.estilo), 2 * MARGEM));
  canvas.width = LARGURA_DA_IMAGEM;
  canvas.height = altura;
  contexto.fillStyle = CORES.fundo;
  contexto.fillRect(0, 0, LARGURA_DA_IMAGEM, altura);
  contexto.fillStyle = CORES.cartao;
  contexto.fillRect(MARGEM / 2, MARGEM / 2, LARGURA_DA_IMAGEM - MARGEM, altura - MARGEM);
  contexto.textBaseline = "top";
  let y = MARGEM;
  for (const { estilo, texto, primeira } of linhas) {
    y += primeira ? estilo.antes ?? 0 : 0;
    if (y + alturaDaLinha(estilo) > altura - MARGEM / 2) break;
    contexto.font = fonteDo(estilo);
    contexto.fillStyle = estilo.cor;
    contexto.fillText(texto, MARGEM, y);
    y += alturaDaLinha(estilo);
  }
  return canvas;
}

/**
 * Entrega a imagem: no celular, pelo compartilhamento do sistema (salvar, WhatsApp…); no
 * computador, como download. Devolve como foi entregue.
 */
export async function salvarImagemDaReceita(sugestao: SugestaoDeReceita): Promise<"compartilhada" | "baixada"> {
  const canvas = desenharReceita(sugestao);
  const blob = await new Promise<Blob>((ok, erro) => canvas.toBlob((b) => (b ? ok(b) : erro(new Error("Não foi possível gerar a imagem."))), "image/png"));
  const nome = nomeDaImagem(sugestao.titulo);
  const arquivo = new File([blob], nome, { type: "image/png" });
  if (navigator.canShare?.({ files: [arquivo] }) && matchMedia("(pointer: coarse)").matches) {
    try {
      await navigator.share({ files: [arquivo], title: sugestao.titulo });
      return "compartilhada";
    } catch (e) {
      if ((e as DOMException).name === "AbortError") return "compartilhada";
    }
  }
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = nome;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return "baixada";
}
