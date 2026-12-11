import { describe, expect, it, vi } from "vitest";
import { lerProblema, mensagemDoProblema, ProblemaDaApi } from "../api/problemas";
import { ehRotaDeLogin, responderLoginFalso } from "../api/login-falso";
import { criarTransporte } from "../api/transporte";

describe("Problem Details", () => {
  it("lê o corpo application/problem+json", async () => {
    const resposta = new Response(JSON.stringify({ title: "Orçamento inválido", status: 422, detail: "O orçamento precisa ser maior que zero." }), { status: 422, headers: { "Content-Type": "application/problem+json" } });
    const erro = await lerProblema(resposta);
    expect(erro).toBeInstanceOf(ProblemaDaApi);
    expect(erro.status).toBe(422);
    expect(mensagemDoProblema(erro)).toBe("O orçamento precisa ser maior que zero.");
  });
  it("monta um problema quando o corpo não segue o formato", async () => {
    const erro = await lerProblema(new Response("falhou", { status: 502, statusText: "Bad Gateway" }));
    expect(mensagemDoProblema(erro)).toBe("Bad Gateway");
  });
});

describe("Login de demonstração (VITE_LOGIN_FALSO=1)", () => {
  it("reconhece as rotas de login", () => {
    expect(ehRotaDeLogin("/api/v1/auth/login")).toBe(true);
    expect(ehRotaDeLogin("http://localhost:5173/api/v1/auth/renovar")).toBe(true);
    expect(ehRotaDeLogin("/api/v1/documentos")).toBe(false);
    expect(ehRotaDeLogin("/api/v1/authx")).toBe(false);
  });
  it("manda o login ao falso e todas as outras rotas à API", async () => {
    const falso = vi.fn(async () => new Response("falso"));
    const real = vi.fn(async () => new Response("real"));
    const transporte = criarTransporte(true, falso, real as unknown as typeof fetch);
    expect(await (await transporte("http://localhost/api/v1/auth/login", { method: "POST" })).text()).toBe("falso");
    for (const rota of ["documentos/abc", "verificacoes", "receitas/perguntas"]) {
      expect(await (await transporte(`http://localhost/api/v1/${rota}`)).text()).toBe("real");
    }
    expect(criarTransporte(false, falso, real as unknown as typeof fetch)).toBe(real);
  });
  it("aceita qualquer e-mail e senha, renova pela sessão e sai", async () => {
    const pedir = (rota: string, corpo?: unknown) => responderLoginFalso(new Request(`http://localhost/api/v1/auth/${rota}`, { method: "POST", body: corpo ? JSON.stringify(corpo) : undefined }));
    expect((await pedir("login", { email: "", senha: "" })).status).toBe(422);
    expect((await pedir("cadastro", { email: "a@exemplo.test", senha: "curta" })).status).toBe(422);
    const sessao = await (await pedir("login", { email: "pessoa@exemplo.test", senha: "qualquer" })).json();
    expect(sessao.pessoa).toMatchObject({ email: "pessoa@exemplo.test", nome: "pessoa" });
    expect(sessao.pessoa.identificador).toMatch(/^[0-9a-f-]{36}$/);
    const cadastro = await (await pedir("cadastro", { email: "nova@exemplo.test", senha: "senha-forte-1" })).json();
    expect(cadastro).toEqual({ verificacao_pendente: false, email: "nova@exemplo.test" });
    expect((await pedir("renovar")).status).toBe(200);
    expect((await pedir("sair")).status).toBe(204);
    expect((await pedir("renovar")).status).toBe(401);
  });
});
