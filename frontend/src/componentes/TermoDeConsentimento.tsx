// Termo de consentimento e transparência dos dados (H6). Usa só as classes que já existem no CSS.
import { useEffect, useState } from "react";
import { aceitarTermo, lerTermo, type TermoDeConsentimento as Termo } from "../api/consentimento";
import { mensagemDoProblema } from "../api/problemas";
import { lerMarkdown } from "../util/markdown";
import { identificadorAnonimo } from "../util/identificadores";

/** O texto do termo, montado em elementos (nunca como HTML). */
export function TextoDoTermo({ texto }: { texto: string }) {
  return (
    <>
      {lerMarkdown(texto).map((bloco, i) => {
        switch (bloco.tipo) {
          case "titulo": return bloco.nivel === 1 ? <h2 key={i}>{bloco.texto}</h2> : <h3 key={i}>{bloco.texto}</h3>;
          case "paragrafo": return <p key={i}>{bloco.texto}</p>;
          case "lista": return <ul key={i}>{bloco.itens.map((item, j) => <li key={j}>{item}</li>)}</ul>;
          case "tabela": return (
            <ul key={i}>
              {bloco.linhas.map((linha, j) => (
                <li key={j}>{linha.map((celula, k) => `${bloco.cabecalho[k]}: ${celula}`).join(" · ")}</li>
              ))}
            </ul>
          );
        }
      })}
    </>
  );
}

/** Lê o termo pela API (rota pública), para a página de transparência e para o aceite. */
export function useTermo() {
  const [termo, setTermo] = useState<Termo | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => { lerTermo().then(setTermo, (e) => setErro(mensagemDoProblema(e))); }, []);
  return { termo, erro };
}

/** Tela de aceite antes do primeiro uso. */
export function AceiteDoTermo({ aoAceitar }: { aoAceitar: () => void }) {
  const { termo, erro } = useTermo();
  const [enviando, setEnviando] = useState(false);
  const [falha, setFalha] = useState<string | null>(null);

  async function aceitar() {
    if (!termo) return;
    setEnviando(true);
    setFalha(null);
    try {
      await aceitarTermo(identificadorAnonimo(), termo.versao);
      aoAceitar();
    } catch (e) {
      setFalha(mensagemDoProblema(e));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <section id="termo-de-consentimento" className="painel">
      <div className="cartao">
        {erro && <p className="erro" role="alert">{erro}</p>}
        {!termo && !erro && <p className="carregando">Carregando o termo…</p>}
        {termo && <TextoDoTermo texto={termo.texto} />}
        {falha && <p className="erro" role="alert">{falha}</p>}
        <button type="button" className="botao largo" disabled={!termo || enviando} onClick={() => void aceitar()}>
          Li e aceito o termo
        </button>
      </div>
    </section>
  );
}

/** "Como usamos seus dados": o mesmo texto, sem pedir aceite. */
export function ComoUsamosSeusDados() {
  const [aberto, setAberto] = useState(false);
  return (
    <details className="mais-opcoes" open={aberto} onToggle={(e) => setAberto((e.target as HTMLDetailsElement).open)}>
      <summary>Como usamos seus dados</summary>
      {aberto && <TextoCarregado />}
    </details>
  );
}

function TextoCarregado() {
  const { termo, erro } = useTermo();
  if (erro) return <p className="erro" role="alert">{erro}</p>;
  return termo ? <TextoDoTermo texto={termo.texto} /> : <p className="carregando">Carregando…</p>;
}
