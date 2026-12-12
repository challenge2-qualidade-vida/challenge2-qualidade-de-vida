// Conversa com o Miau-ricio (receitas e alimentação, spec 24). O chat da Mia, que vai acionar
// todos os gatos por POST /conversas com SSE, ainda não existe no backend; enquanto isso, cada
// pergunta vai direto a POST /receitas/perguntas. A resposta cita as fontes [n] (RN10) e, quando
// a base não tem a informação, diz que não encontrou (RN11).
import { AvaliacaoDaResposta } from "../componentes/AvaliacaoDaResposta";
import { Cronometro } from "../componentes/Cronometro";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { TextoComFontes, type RespostaDaPergunta } from "../componentes/RespostaDoMiauricio";
import { api, exigir } from "../api/cliente";
import { mensagemDoProblema } from "../api/problemas";
import { CabecalhoDaTela } from "../componentes/CabecalhoDaTela";
import { ComoFunciona } from "../componentes/ComoFunciona";
import { useNavegacao } from "../estado/navegacao";
import { cabecalhosDeIdentificacao } from "../util/identificadores";
import { PASSOS_DAS_RECEITAS } from "../util/receitas";

export type { RespostaDaPergunta };

const SUGESTOES = [
  "Que receita posso fazer com arroz, ovo e tomate?",
  "O que fazer com banana muito madura?",
  "Como guardar folhas verdes na geladeira?",
  "O que são alimentos ultraprocessados?",
];

interface Mensagem {
  id: number;
  quem: "usuario" | "assistente";
  texto: string;
  pensando?: boolean;
  resposta?: RespostaDaPergunta;
  /** A pergunta que esta resposta atende, para o arquivo da receita. */
  pergunta?: string;
}

function LinhaDaMensagem({ m, fim }: { m: Mensagem; fim: (no: HTMLElement | null) => void }) {
  if (m.quem === "usuario") return <div className="msg usuario" ref={fim}>{m.texto}</div>;
  return (
    <div className="linha-msg" ref={fim}>
      <img src="img/miauricio.webp" alt="" className="avatar" />
      <div className={`msg assistente${m.pensando ? " pensando" : ""}`} data-encontrou={m.resposta?.encontrou}>
        {m.resposta ? <TextoComFontes resposta={m.resposta} id={m.id} /> : m.texto}
        {m.pensando && <Cronometro />}
        {m.resposta && <span className="meta-msg">{`Respondido em ${m.resposta.segundos.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s`}</span>}
        {m.resposta?.id_da_resposta && <AvaliacaoDaResposta idDaResposta={m.resposta.id_da_resposta} />}
      </div>
    </div>
  );
}

export function Conversa({ visivel }: { visivel: boolean }) {
  const { perguntaPendente, limparPergunta, retomada, limparRetomada } = useNavegacao();
  const [mensagens, setMensagens] = useState<Mensagem[]>([]);
  const [texto, setTexto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const campo = useRef<HTMLInputElement>(null);
  const contador = useRef(0);

  // Atalhos de outras telas: o texto entra no campo, pronto para completar.
  useEffect(() => {
    if (perguntaPendente === null || !visivel) return;
    setTexto(perguntaPendente);
    campo.current?.focus();
    limparPergunta();
  }, [perguntaPendente, visivel, limparPergunta]);

  // "Continuar a conversa" do histórico (spec 186): a pergunta e a resposta voltam para o chat.
  useEffect(() => {
    if (!retomada || retomada.agente !== "miau-ricio" || !visivel) return;
    const idPessoa = ++contador.current, idResposta = ++contador.current;
    const resposta = retomada.dados.receitas ?? undefined;
    setMensagens((ms) => [...ms,
      { id: idPessoa, quem: "usuario", texto: retomada.pergunta },
      { id: idResposta, quem: "assistente", texto: retomada.resposta, resposta, pergunta: retomada.pergunta }]);
    limparRetomada();
    campo.current?.focus();
  }, [retomada, visivel, limparRetomada]);

  const atualizar = (id: number, mudanca: Partial<Mensagem>) => setMensagens((ms) => ms.map((m) => (m.id === id ? { ...m, ...mudanca } : m)));

  async function enviar(pergunta: string) {
    const idPessoa = ++contador.current, idResposta = ++contador.current;
    setMensagens((ms) => [...ms,
      { id: idPessoa, quem: "usuario", texto: pergunta },
      { id: idResposta, quem: "assistente", texto: "Procurando na base e escrevendo a resposta… (o LLM local pode levar alguns segundos)", pensando: true, pergunta }]);
    setEnviando(true);
    try {
      const resposta = await exigir(api.POST("/receitas/perguntas", {
        params: { header: cabecalhosDeIdentificacao() },
        body: { pergunta },
      }));
      atualizar(idResposta, { texto: resposta.texto, resposta, pensando: false });
    } catch (e) {
      atualizar(idResposta, { texto: "Desculpe, algo deu errado: " + mensagemDoProblema(e), pensando: false });
    } finally {
      setEnviando(false);
    }
  }

  function aoEnviar(evento: FormEvent) {
    evento.preventDefault();
    const pergunta = texto.trim();
    if (!pergunta) return;
    setTexto("");
    void enviar(pergunta);
  }

  const rolarAteOFim = (no: HTMLElement | null) => no?.scrollIntoView({ behavior: "smooth", block: "end" });

  return (
    <section id="aba-chat" className="painel" hidden={!visivel}>
      <CabecalhoDaTela gato="miauricio" titulo="Receitas e alimentação" nota="O Miau-ricio responde com a base de conhecimento do EconoMIA e cita as fontes." />
      <div className="chat">
        <div className="cartao ajuda-do-chat"><ComoFunciona chave="receitas" passos={PASSOS_DAS_RECEITAS} recolherDepois visivel={visivel} /></div>
        <div id="mensagens" className="mensagens" aria-live="polite">
          <div className="linha-msg"><img src="img/miauricio.webp" alt="" className="avatar" /><div className="msg assistente">Oi! Me diga os ingredientes que você tem e eu sugiro uma receita, ou pergunte sobre alimentação, aproveitamento e conservação dos alimentos.</div></div>
          {mensagens.map((m, i) => <LinhaDaMensagem key={m.id} m={m} fim={i === mensagens.length - 1 ? rolarAteOFim : () => {}} />)}
        </div>
        <div className="sugestoes" id="sugestoes" hidden={mensagens.length > 0}>
          {SUGESTOES.map((s) => (
            <button type="button" className="sugestao" key={s} disabled={enviando} onClick={() => void enviar(s)}>{s}</button>
          ))}
        </div>
        <form id="form-chat" className="form-chat" onSubmit={aoEnviar}>
          <input type="text" name="mensagem" maxLength={500} placeholder="Escreva sua pergunta…" autoComplete="off" required value={texto} onChange={(e) => setTexto(e.target.value)} ref={campo} />
          <button type="submit" className="botao botao-redondo" aria-label="Enviar" disabled={enviando}>➤</button>
        </form>
        <p className="nota">Aqui você fala direto com o Miau-ricio. Para mandar a foto de um recibo ou verificar uma alegação, converse com a Mia.</p>
      </div>
    </section>
  );
}
