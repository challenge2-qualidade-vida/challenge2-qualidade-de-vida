// Telas de entrar e de criar conta, montadas com as mesmas peças das outras telas (cabeçalho com
// gato, cartão de formulário, campos e botão largo), sem estilo novo. O cadastro manda o link de
// verificação por e-mail (fase 2b); o botão do Google aparece com VITE_GOOGLE_CLIENT_ID.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { mensagemDoProblema, ProblemaDaApi } from "../api/problemas";
import { cadastrar, entrar, entrarComGoogle, reenviarVerificacao } from "../autenticacao/sessao";
import { CabecalhoDaTela } from "../componentes/CabecalhoDaTela";
import { identificadorAnonimo } from "../util/identificadores";

const CLIENTE_DO_GOOGLE = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;
const SCRIPT_DO_GOOGLE = "https://accounts.google.com/gsi/client";

interface GoogleIdentity {
  accounts: { id: {
    initialize(opcoes: { client_id: string; callback: (r: { credential: string }) => void }): void;
    renderButton(lugar: HTMLElement, opcoes: Record<string, string>): void;
  } };
}

/** Mensagem do link do e-mail, lida da URL (?email=verificado ou ?email=link-invalido). */
export function avisoDaVerificacao(busca: string): string | null {
  const situacao = new URLSearchParams(busca).get("email");
  if (situacao === "verificado") return "E-mail confirmado! Agora é só entrar.";
  if (situacao === "link-invalido") return "Este link venceu ou já foi usado. Entre para pedir outro.";
  return null;
}

function BotaoDoGoogle({ aoErrar }: { aoErrar: (mensagem: string) => void }) {
  const lugar = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!CLIENTE_DO_GOOGLE) return;
    const montar = () => {
      const google = (window as unknown as { google?: GoogleIdentity }).google;
      if (!google || !lugar.current) return;
      google.accounts.id.initialize({
        client_id: CLIENTE_DO_GOOGLE,
        callback: (r) => { entrarComGoogle(r.credential, identificadorAnonimo()).catch((e) => aoErrar(mensagemDoProblema(e))); },
      });
      google.accounts.id.renderButton(lugar.current, { theme: "outline", size: "large", text: "continue_with", locale: "pt-BR" });
    };
    if (document.querySelector(`script[src="${SCRIPT_DO_GOOGLE}"]`)) { montar(); return; }
    const script = document.createElement("script");
    script.src = SCRIPT_DO_GOOGLE;
    script.async = true;
    script.onload = montar;
    document.head.append(script);
  }, [aoErrar]);
  if (!CLIENTE_DO_GOOGLE) return null;
  return <div ref={lugar} className="centro" />;
}

/** Texto da janela que avisa que o link de verificação foi para o e-mail (cadastro ou reenvio). */
export function textoDoLinkEnviado(email: string, reenvio: boolean): string {
  return reenvio
    ? `Se existir uma conta para ${email}, mandamos um novo link. Abra o e-mail para confirmar a conta e depois entre.`
    : `Enviamos um link para ${email}. Abra o e-mail para confirmar a conta e depois entre.`;
}

// Janela (pop-up) do link enviado. Fecha no botão, no Esc ou clicando fora, e deixa a pessoa no login.
function JanelaDoLink({ texto, aoFechar }: { texto: string; aoFechar: () => void }) {
  const botao = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    botao.current?.focus();
    const aoTeclar = (e: KeyboardEvent) => { if (e.key === "Escape") aoFechar(); };
    document.addEventListener("keydown", aoTeclar);
    return () => document.removeEventListener("keydown", aoTeclar);
  }, [aoFechar]);
  return (
    <div className="fundo-janela" onClick={(e) => { if (e.target === e.currentTarget) aoFechar(); }}>
      <div className="janela-aviso" role="dialog" aria-modal="true" aria-labelledby="titulo-janela-link" aria-describedby="texto-janela-link">
        <p className="icone-janela" aria-hidden="true">📬</p>
        <h2 id="titulo-janela-link">Confira o seu e-mail</h2>
        <p id="texto-janela-link">{texto}</p>
        <button ref={botao} type="button" className="botao largo" onClick={aoFechar}>Ir para o login</button>
      </div>
    </div>
  );
}

export function Acesso() {
  const [modo, setModo] = useState<"entrar" | "cadastro">("entrar");
  const [nome, setNome] = useState("");
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(() => avisoDaVerificacao(window.location.search));
  const [podeReenviar, setPodeReenviar] = useState(false);
  const [linkEnviado, setLinkEnviado] = useState<string | null>(null);
  const novo = modo === "cadastro";

  async function enviar(evento: FormEvent) {
    evento.preventDefault();
    setEnviando(true);
    setErro(null);
    setAviso(null);
    setPodeReenviar(false);
    try {
      if (novo) {
        const feito = await cadastrar(nome.trim(), email.trim(), senha, identificadorAnonimo());
        if (feito.verificacao_pendente) {
          setLinkEnviado(textoDoLinkEnviado(feito.email, false));
          setModo("entrar");
          setSenha("");
          setPodeReenviar(true);
        }
      } else await entrar(email.trim(), senha);
    } catch (e) {
      if (!novo && e instanceof ProblemaDaApi && e.status === 403) setPodeReenviar(true);
      setErro((novo ? "Não foi possível criar a conta: " : "Não foi possível entrar: ") + mensagemDoProblema(e));
    } finally {
      setEnviando(false);
    }
  }

  async function reenviar() {
    await reenviarVerificacao(email.trim());
    setErro(null);
    setAviso(null);
    setLinkEnviado(textoDoLinkEnviado(email.trim(), true));
  }

  return (
    <section id={novo ? "aba-cadastro" : "aba-entrar"} className="painel">
      <CabecalhoDaTela gato="mia" titulo={novo ? "Criar conta" : "Entrar"} nota={novo ? "Seus recibos e o gasto do mês ficam ligados à sua conta." : "Entre para enviar recibos e conversar com a turma da EconoMIA."} />
      {aviso && <p className="nota centro" role="status">{aviso}</p>}
      <form className="cartao formulario" onSubmit={enviar}>
        {novo && (
          <label className="campo">
            <span className="rotulo">🙂 Como podemos te chamar?</span>
            <input type="text" name="nome" autoComplete="given-name" required value={nome} onChange={(e) => setNome(e.target.value)} />
          </label>
        )}
        <label className="campo">
          <span className="rotulo">✉️ E-mail</span>
          <input type="email" name="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="campo">
          <span className="rotulo">🔒 Senha</span>
          <input type="password" name="senha" autoComplete={novo ? "new-password" : "current-password"} minLength={novo ? 8 : undefined} required value={senha} onChange={(e) => setSenha(e.target.value)} />
        </label>
        {novo && <p className="nota">Use pelo menos 8 caracteres. Ao criar a conta, você concorda com o termo em "Como usamos seus dados", no rodapé.</p>}
        <button type="submit" className="botao largo" disabled={enviando}>{novo ? "Criar conta" : "Entrar"}</button>
      </form>
      <BotaoDoGoogle aoErrar={setErro} />
      <div className="erro" hidden={!erro}>{erro}</div>
      {podeReenviar && email.trim() && (
        <p className="nota centro">
          <button type="button" className="sugestao" onClick={() => void reenviar()}>Mandar o link de novo</button>
        </p>
      )}
      <p className="nota centro">
        {novo ? "Já tem conta? " : "Ainda não tem conta? "}
        <button type="button" className="sugestao" onClick={() => { setModo(novo ? "entrar" : "cadastro"); setErro(null); }}>{novo ? "Entrar" : "Criar conta"}</button>
      </p>
      {linkEnviado && <JanelaDoLink texto={linkEnviado} aoFechar={() => { setLinkEnviado(null); setModo("entrar"); }} />}
    </section>
  );
}
