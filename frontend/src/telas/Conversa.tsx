// Conversa com o Miau-ricio (receitas e alimentação, spec 24). O chat da Mia, que vai acionar
// todos os gatos por POST /conversas com SSE, ainda não existe no backend; enquanto isso, cada
// pergunta vai direto a POST /receitas/perguntas. A resposta cita as fontes [n] (RN10) e, quando
// a base não tem a informação, diz que não encontrou (RN11).
import { AvaliacaoDaResposta } from "../componentes/AvaliacaoDaResposta";
import { Cronometro } from "../componentes/Cronometro";
import { BaixarReceita } from "../componentes/HistoricoDeConversas";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, exigir } from "../api/cliente";
import type { components } from "../api/esquema";
import { mensagemDoProblema } from "../api/problemas";
import { CabecalhoDaTela } from "../componentes/CabecalhoDaTela";
import { ComoFunciona } from "../componentes/ComoFunciona";
import { JanelaDaReceita } from "../componentes/JanelaDaReceita";
import { useNavegacao } from "../estado/navegacao";
import { paragrafos, separarCitacoes, separarNegrito } from "../util/citacoes";
import { cabecalhosDeIdentificacao } from "../util/identificadores";
import { PASSOS_DAS_RECEITAS, resumoDoQueFalta, type SugestaoDeReceita } from "../util/receitas";

export type RespostaDaPergunta = components["schemas"]["RespostaDaPergunta"];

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

/** Texto da resposta com as citações [n] ligadas às fontes da mesma mensagem. */
export function TextoComFontes({ resposta, id }: { resposta: RespostaDaPergunta; id: number }) {
  const [aberta, setAberta] = useState<SugestaoDeReceita | null>(null);
  const numeros = new Set(resposta.fontes.map((f) => f.numero));
  const sugestoes = resposta.sugestoes ?? [];
  // com sugestões, o texto traz a frase do "não encontrei" e a mesma lista; a lista vem dos dados
  const textos = sugestoes.length ? paragrafos(resposta.texto).slice(0, 1) : paragrafos(resposta.texto);
  return (
    <>
      {textos.map((paragrafo, i) => (
        <p key={i} className="paragrafo-resposta">
          {separarCitacoes(paragrafo, numeros).map((parte, j) =>
            parte.tipo === "texto"
              ? separarNegrito(parte.valor).map((pedaco, k) => (pedaco.negrito ? <b key={`${j}-${k}`}>{pedaco.valor}</b> : <span key={`${j}-${k}`}>{pedaco.valor}</span>))
              : <a key={j} className="citacao" href={`#fonte-${id}-${parte.numero}`}>[{parte.numero}]</a>,
          )}
        </p>
      ))}
      {sugestoes.length > 0 && (
        <ul className="sugestoes-de-receita">
          {sugestoes.map((s) => (
            <li key={s.titulo}>
              <button type="button" className="cartao-sugestao" onClick={() => setAberta(s)} aria-haspopup="dialog">
                <b>{s.titulo}</b>
                <span className="tem">{`✅ Você tem: ${s.usa.join(", ")}`}</span>
                <span className={s.lista_completa ? "falta" : "falta incerta"}>{`🛒 ${resumoDoQueFalta(s)}`}</span>
                <span className="ver-receita">Ver a receita completa →</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {aberta && <JanelaDaReceita sugestao={aberta} aoFechar={() => setAberta(null)} />}

      {resposta.faltando.length > 0 && (
        <div className="faltando">
          <b>Ingredientes que faltam</b>
          <ul>{resposta.faltando.map((f) => <li key={f.receita}>{`${f.receita}: ${f.ingredientes.join(", ")}`}</li>)}</ul>
        </div>
      )}
      {resposta.fontes.length > 0 && (
        <ol className="fontes-resposta">
          {resposta.fontes.map((fonte) => (
            <li key={fonte.numero} id={`fonte-${id}-${fonte.numero}`}>
              <span className="suave">[{fonte.numero}] {fonte.tipo === "receita" ? "Receita" : "Orientação"} · </span>
              {fonte.url ? fonte.descricao.replace(` ${fonte.url}`, "") : fonte.descricao}
              {fonte.url && <> <a href={fonte.url} target="_blank" rel="noreferrer">abrir ↗</a></>}
            </li>
          ))}
        </ol>
      )}
    </>
  );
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
        {m.resposta && <BaixarReceita pergunta={m.pergunta ?? ""} resposta={m.resposta} />}
        {m.resposta?.id_da_resposta && <AvaliacaoDaResposta idDaResposta={m.resposta.id_da_resposta} />}
      </div>
    </div>
  );
}

export function Conversa({ visivel }: { visivel: boolean }) {
  const { perguntaPendente, limparPergunta } = useNavegacao();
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
