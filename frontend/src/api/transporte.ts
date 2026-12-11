// Por onde as chamadas passam. Tudo vai à API de verdade, inclusive o login (/auth), que o backend
// atende desde a fase 2b (cadastro, e-mail, Google). VITE_LOGIN_FALSO=1 volta ao login de
// demonstração (src/api/login-falso), para mostrar as telas sem o PostgreSQL e o Redis.
import { ehRotaDeLogin, responderLoginFalso } from "./login-falso";

export const usandoLoginFalso = import.meta.env.VITE_LOGIN_FALSO === "1";

const real: typeof fetch = (entrada, opcoes) => fetch(entrada, { credentials: "include", ...opcoes });

export function criarTransporte(
  loginFalso: boolean,
  falso: (pedido: Request) => Promise<Response> = responderLoginFalso,
  verdadeiro: typeof fetch = real,
): typeof fetch {
  if (!loginFalso) return verdadeiro;
  return (entrada, opcoes) => {
    const pedido = new Request(entrada, opcoes);
    return ehRotaDeLogin(pedido.url) ? falso(pedido) : verdadeiro(pedido);
  };
}

export const transporte: typeof fetch = criarTransporte(usandoLoginFalso);
