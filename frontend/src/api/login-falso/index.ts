// Login de demonstração (VITE_LOGIN_FALSO=1): o login, o cadastro, a renovação e a saída são
// respondidos aqui, sem o backend. Qualquer e-mail e senha entram, e o cadastro já entra, sem a
// verificação do e-mail. Todas as outras rotas vão à API de verdade.
import type { components } from "../esquema";

type Esquemas = components["schemas"];

// O "cookie" de renovação fica na sessão do navegador.
const COOKIE = "economia-falso-renovacao";
const lerSessao = () => { try { return sessionStorage.getItem(COOKIE); } catch { return null; } };
const gravarSessao = (valor: string | null) => {
  try {
    if (valor === null) sessionStorage.removeItem(COOKIE);
    else sessionStorage.setItem(COOKIE, valor);
  } catch { /* navegação privada */ }
};

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });
}

function problema(status: number, title: string, detail?: string) {
  const corpo: Esquemas["Problema"] = { type: "about:blank", title, status, ...(detail ? { detail } : {}) };
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/problem+json" } });
}

const IDENTIFICADOR_FALSO = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c";

function sessao(email: string, nome?: string): Esquemas["Sessao"] {
  const pessoa = { email, nome: nome ?? email.split("@")[0], identificador: IDENTIFICADOR_FALSO };
  gravarSessao(JSON.stringify(pessoa));
  return { token_acesso: `falso.${Date.now()}`, expira_em_s: 900, pessoa };
}

/** A rota é de login (/auth/...)? */
export const ehRotaDeLogin = (url: string) => /^\/api\/v1\/auth(\/|$)/.test(new URL(url, "http://local").pathname);

export async function responderLoginFalso(pedido: Request): Promise<Response> {
  const caminho = new URL(pedido.url, "http://local").pathname.replace(/^\/api\/v1/, "");
  const rota = `${pedido.method} ${caminho}`;
  if (rota === "POST /auth/login" || rota === "POST /auth/cadastro") {
    const corpo = await pedido.json();
    if (!corpo.email || !corpo.senha) return problema(422, "Dados incompletos", "Informe o e-mail e a senha.");
    if (rota === "POST /auth/cadastro" && corpo.senha.length < 8) return problema(422, "Senha curta", "A senha precisa ter pelo menos 8 caracteres.");
    if (rota === "POST /auth/cadastro") {
      sessao(corpo.email, corpo.nome);
      return json({ verificacao_pendente: false, email: corpo.email }, 201);
    }
    return json(sessao(corpo.email, corpo.nome));
  }
  if (rota === "POST /auth/renovar") {
    const guardada = lerSessao();
    if (!guardada) return problema(401, "Sessão encerrada");
    const { email, nome } = JSON.parse(guardada);
    return json(sessao(email, nome));
  }
  if (rota === "POST /auth/sair") {
    gravarSessao(null);
    return new Response(null, { status: 204 });
  }
  return problema(404, "Rota de login não existe", rota);
}
