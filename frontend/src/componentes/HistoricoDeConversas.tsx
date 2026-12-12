// Histórico de conversas dos últimos 3 dias (RN41). Cada resposta aparece como no chat (negrito
// sem asteriscos, fontes e receitas que abrem), e "Continuar a conversa" leva a pergunta e a
// resposta para a tela do gato (spec 186). Só as classes que já existem no CSS.
import { useEffect, useState } from "react";
import { api, exigir } from "../api/cliente";
import type { components } from "../api/esquema";
import { mensagemDoProblema } from "../api/problemas";
import { useNavegacao } from "../estado/navegacao";
import { paragrafos, separarNegrito } from "../util/citacoes";
import { TextoComFontes } from "./RespostaDoMiauricio";

type MensagemDoHistorico = components["schemas"]["MensagemDoHistorico"];

const NOMES = { "miau-ricio": "Miau-ricio", verificacao: "Verificação", mia: "Mia" } as const;

/** O texto com o negrito em Markdown (**texto**) em negrito, sem os asteriscos. */
export function TextoComNegrito({ texto }: { texto: string }) {
  return (
    <>
      {paragrafos(texto).map((p, i) => (
        <p key={i} className="paragrafo-resposta">
          {separarNegrito(p).map((pedaco, k) => (pedaco.negrito ? <b key={k}>{pedaco.valor}</b> : <span key={k}>{pedaco.valor}</span>))}
        </p>
      ))}
    </>
  );
}

/** A resposta guardada, como no chat: a do Miau-ricio com fontes e receitas; as outras, o texto. */
export function RespostaGuardada({ mensagem }: { mensagem: MensagemDoHistorico }) {
  const receitas = mensagem.dados.receitas ?? mensagem.dados.blocos?.receitas;
  if (receitas) return <TextoComFontes resposta={receitas} id={mensagem.id ?? mensagem.criada_em} />;
  return <TextoComNegrito texto={mensagem.resposta} />;
}

export function HistoricoDeConversas() {
  const { retomar } = useNavegacao();
  const [mensagens, setMensagens] = useState<MensagemDoHistorico[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  async function carregar() {
    setErro(null);
    try {
      setMensagens(await exigir(api.GET("/historico")));
    } catch (e) {
      setErro(mensagemDoProblema(e));
    }
  }

  async function apagar() {
    const { response } = await api.DELETE("/historico");
    if (response.ok) setMensagens([]);
  }

  useEffect(() => { void carregar(); }, []);

  return (
    <div className="cartao">
      <h2>🕘 Suas conversas dos últimos 3 dias</h2>
      <p className="nota">Depois de 3 dias, as conversas são apagadas. Para guardar uma receita, abra a receita e baixe a imagem.</p>
      {erro && <p className="erro" role="alert">{erro}</p>}
      {mensagens === null && !erro && <p className="carregando">Carregando…</p>}
      {mensagens?.length === 0 && <p className="nota">Nenhuma conversa ainda.</p>}
      {mensagens?.map((m, i) => (
        <details key={m.id ?? i} className="mais-opcoes">
          <summary>{`${NOMES[m.agente]} · ${new Date(m.criada_em).toLocaleString("pt-BR")} · ${m.pergunta}`}</summary>
          <div className="msg assistente">
            <RespostaGuardada mensagem={m} />
          </div>
          {m.agente !== "verificacao" && (
            <button type="button" className="sugestao" onClick={() => retomar(m)}>💬 Continuar a conversa</button>
          )}
        </details>
      ))}
      {!!mensagens?.length && (
        <button type="button" className="botao-secundario largo" onClick={() => void apagar()}>Apagar o histórico</button>
      )}
    </div>
  );
}
