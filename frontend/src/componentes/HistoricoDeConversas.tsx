// Histórico de conversas dos últimos 3 dias (RN41) e o botão "Baixar receita". Só as classes que
// já existem no CSS.
import { useEffect, useState } from "react";
import { api, exigir } from "../api/cliente";
import type { components } from "../api/esquema";
import { mensagemDoProblema } from "../api/problemas";
import { baixarArquivo, nomeDoArquivo, receitaEmTexto, temReceita } from "../util/receita";

type MensagemDoHistorico = components["schemas"]["MensagemDoHistorico"];
type RespostaDaPergunta = components["schemas"]["RespostaDaPergunta"];

const NOMES = { "miau-ricio": "Miau-ricio", verificacao: "Verificação", mia: "Mia" } as const;

export function BaixarReceita({ pergunta, resposta }: { pergunta: string; resposta: RespostaDaPergunta | null | undefined }) {
  if (!temReceita(resposta)) return null;
  return (
    <button type="button" className="sugestao" onClick={() => baixarArquivo(nomeDoArquivo(pergunta, resposta), receitaEmTexto(pergunta, resposta))}>
      ⬇️ Baixar receita
    </button>
  );
}

export function HistoricoDeConversas() {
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
      <p className="nota">Depois de 3 dias, as conversas são apagadas. Para guardar uma receita, baixe o arquivo.</p>
      {erro && <p className="erro" role="alert">{erro}</p>}
      {mensagens === null && !erro && <p className="carregando">Carregando…</p>}
      {mensagens?.length === 0 && <p className="nota">Nenhuma conversa ainda.</p>}
      {mensagens?.map((m, i) => (
        <details key={m.id ?? i} className="mais-opcoes">
          <summary>{`${NOMES[m.agente]} · ${new Date(m.criada_em).toLocaleString("pt-BR")} · ${m.pergunta}`}</summary>
          <p className="paragrafo-resposta">{m.resposta}</p>
          <BaixarReceita pergunta={m.pergunta} resposta={m.dados.receitas} />
        </details>
      ))}
      {!!mensagens?.length && (
        <button type="button" className="botao-secundario largo" onClick={() => void apagar()}>Apagar o histórico</button>
      )}
    </div>
  );
}
