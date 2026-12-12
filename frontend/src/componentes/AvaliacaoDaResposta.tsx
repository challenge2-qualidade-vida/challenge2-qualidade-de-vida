// A pessoa diz se a resposta foi útil (G3): 👍 ou 👎, com motivo e comentário opcionais.
// Usa só as classes que já existem no CSS.
import { useState } from "react";
import { avaliarResposta, MOTIVOS_DA_AVALIACAO, type MotivoDaAvaliacao } from "../api/consentimento";
import { mensagemDoProblema } from "../api/problemas";
import { EVENTO_BUSCA_ABERTA, textoDaBuscaAberta } from "../util/buscas";
import { identificadorAnonimo } from "../util/identificadores";

const TAMANHO_DO_COMENTARIO = 500;

export function AvaliacaoDaResposta({ idDaResposta }: { idDaResposta: string }) {
  const [etapa, setEtapa] = useState<"escolher" | "detalhar" | "enviada">("escolher");
  const [motivo, setMotivo] = useState<MotivoDaAvaliacao | "">("");
  const [comentario, setComentario] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [busca, setBusca] = useState<string | null>(null);

  async function enviar(util: boolean) {
    setErro(null);
    try {
      const aberta = await avaliarResposta(idDaResposta, identificadorAnonimo(), {
        util,
        motivo: util || !motivo ? null : motivo,
        comentario: util ? null : comentario.trim() || null,
      });
      // o 👎 numa receita abre a busca na web (RN26): a pessoa fica sabendo e o app avisa depois
      if (aberta) {
        setBusca(textoDaBuscaAberta(aberta.alimentos));
        window.dispatchEvent(new Event(EVENTO_BUSCA_ABERTA));
      }
      setEtapa("enviada");
    } catch (e) {
      setErro(mensagemDoProblema(e));
    }
  }

  if (etapa === "enviada") return <p className="nota" role="status">{busca ? `Obrigado pela avaliação! ${busca}` : "Obrigado pela avaliação!"}</p>;

  return (
    <div className="avaliacao-da-resposta">
      {etapa === "escolher" && (
        <div className="chips">
          <span className="nota">Esta resposta ajudou?</span>
          <button type="button" className="sugestao" aria-label="Sim, ajudou" onClick={() => void enviar(true)}>👍</button>
          <button type="button" className="sugestao" aria-label="Não ajudou" onClick={() => setEtapa("detalhar")}>👎</button>
        </div>
      )}
      {etapa === "detalhar" && (
        <form onSubmit={(e) => { e.preventDefault(); void enviar(false); }}>
          <select aria-label="Motivo" value={motivo} onChange={(e) => setMotivo(e.target.value as MotivoDaAvaliacao | "")}>
            <option value="">Qual foi o problema? (opcional)</option>
            {MOTIVOS_DA_AVALIACAO.map((m) => <option key={m.valor} value={m.valor}>{m.texto}</option>)}
          </select>
          <input
            type="text"
            aria-label="Comentário"
            maxLength={TAMANHO_DO_COMENTARIO}
            placeholder={motivo === "nao_encontrou_receita" ? "Qual receita você procurava?" : "Comentário (opcional, sem dados pessoais)"}
            value={comentario}
            onChange={(e) => setComentario(e.target.value)}
          />
          <button type="submit" className="botao-secundario">Enviar</button>
        </form>
      )}
      {erro && <p className="erro" role="alert">{erro}</p>}
    </div>
  );
}
