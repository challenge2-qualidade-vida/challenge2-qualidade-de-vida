// Escolhe por onde as chamadas passam: a API de verdade ou os dados falsos tipados.
// VITE_DADOS_FALSOS=1 liga os dados falsos (src/api/dados-falsos), sem mudar nada nas telas.
// VITE_API_REAL lista as rotas que vão à API de verdade mesmo com os dados falsos ligados
// (ex.: "documentos"). É o modo da entrega (npm run dev:entrega): o backend ainda não tem login
// nem as rotas das outras telas, então só a leitura de notas usa a API real.
import { responderComDadosFalsos } from "./dados-falsos";

export const usandoDadosFalsos = import.meta.env.VITE_DADOS_FALSOS === "1";

/** Prefixos de rota (sem /api/v1) que vão à API de verdade. */
export const rotasReais = (valor: string | undefined = import.meta.env.VITE_API_REAL): string[] =>
  (valor ?? "").split(",").map((s) => s.trim().replace(/^\/+/, "")).filter(Boolean);

/** A URL vai à API de verdade? Compara o caminho sem /api/v1 com os prefixos. */
export function vaiParaApiReal(url: string, prefixos: string[]): boolean {
  const caminho = new URL(url, "http://local").pathname.replace(/^\/api\/v1\/?/, "");
  return prefixos.some((p) => caminho === p || caminho.startsWith(`${p}/`));
}

const real: typeof fetch = (entrada, opcoes) => fetch(entrada, { credentials: "include", ...opcoes });

export function criarTransporte(
  falsos: boolean,
  prefixos: string[],
  falso: (pedido: Request) => Promise<Response> = responderComDadosFalsos,
  verdadeiro: typeof fetch = real,
): typeof fetch {
  if (!falsos) return verdadeiro;
  return (entrada, opcoes) => {
    const pedido = new Request(entrada, opcoes);
    return vaiParaApiReal(pedido.url, prefixos) ? verdadeiro(pedido) : falso(pedido);
  };
}

/** A tela mostra que a leitura é de verdade quando os documentos vão à API real. */
export const documentosNaApiReal = !usandoDadosFalsos || vaiParaApiReal("/api/v1/documentos", rotasReais());

export const transporte: typeof fetch = criarTransporte(usandoDadosFalsos, rotasReais());
