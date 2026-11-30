// Por onde as chamadas passam. Tudo vai à API de verdade, menos o login (/auth), que o backend
// ainda não tem e é respondido pelo login falso. VITE_LOGIN_FALSO=0 manda o login à API também,
// para quando o /auth existir.
import { ehRotaDeLogin, responderLoginFalso } from "./login-falso";

export const usandoLoginFalso = import.meta.env.VITE_LOGIN_FALSO !== "0";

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
