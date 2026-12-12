// Chat da Mia (spec sem-issue-chat-da-mia): a pessoa escreve e, se quiser, anexa a foto de um
// recibo. A Mia escolhe o gato (Miau-ricio, Recibaldo ou a verificação), confere a resposta
// (RN14) e manda tudo por SSE. Cada resposta mostra o que o gato devolveu: a receita com as
// fontes, o veredito ou a nota lida, que a pessoa revisa ali mesmo (RN09).
import { AvaliacaoDaResposta } from "../componentes/AvaliacaoDaResposta";
import { Cronometro } from "../componentes/Cronometro";
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { api, exigir } from "../api/cliente";
import { mensagemDoProblema, ProblemaDaApi } from "../api/problemas";
import { enviarMensagem } from "../api/sse";
import { CabecalhoDaTela } from "../componentes/CabecalhoDaTela";
import { ComoFunciona } from "../componentes/ComoFunciona";
import { TextoComFontes } from "../componentes/RespostaDoMiauricio";
import { useNavegacao } from "../estado/navegacao";
import { ACEITA, mimeDoArquivo, tamanhoDoArquivo, type AcaoNaRevisao, type ResultadoDoDocumento } from "../util/documentos";
import { paragrafos, separarNegrito } from "../util/citacoes";
import { identificadorAnonimo } from "../util/identificadores";
import {
  MENSAGEM_DO_ARRASTE, NOMES_DOS_AGENTES, PASSOS_DA_MIA, RESPOSTA_INICIAL, SUGESTOES_DA_MIA, aplicarEvento, arquivoSolto, arrastaArquivo,
  avisoParaMostrar, fotoDoAgente, mostrarReceitasComFontes, problemaDoAnexo, situacaoDaResposta, type RespostaDaMia,
} from "../util/mia";
import { ResultadoDoEnvio, revisarDocumento } from "./Documento";
import { VereditoDaVerificacao } from "./Verificar";

interface Mensagem {
  id: number;
  texto: string;
  anexo: string | null;
  resposta: RespostaDaMia;
}

/** O que o gato devolveu, já conferido pela Mia. */
export function CorpoDaResposta({ resposta, id, aoRevisar }: {
  resposta: RespostaDaMia; id: number; aoRevisar?: (documentoId: string, acoes: AcaoNaRevisao[]) => Promise<void>; pergunta?: string;
}) {
  const { blocos } = resposta;
  const situacao = situacaoDaResposta(resposta);
  const aviso = avisoParaMostrar(blocos);
  const documento = blocos?.documento as ResultadoDoDocumento | null | undefined;
  return (
    <>
      {situacao && <span className="situacao-mia">{situacao}<Cronometro /></span>}
      {blocos?.veredito
        ? <VereditoDaVerificacao resultado={blocos.veredito} />
        : mostrarReceitasComFontes(blocos)
          ? <TextoComFontes resposta={blocos!.receitas!} id={id} />
          // O negrito em Markdown (**texto**) que o LLM usa aparece em negrito, sem asteriscos.
          : resposta.textos.map((t, i) => (
            <p key={i} className="paragrafo-resposta">
              {separarNegrito(t).map((pedaco, k) => (pedaco.negrito ? <b key={k}>{pedaco.valor}</b> : <span key={k}>{pedaco.valor}</span>))}
            </p>
          ))}
      {aviso && <p className="aviso-mia" role="status">⚠️ {aviso}</p>}
      {documento && (
        <div className="documento-na-conversa">
          <ResultadoDoEnvio resultado={documento} noChat aoRevisar={aoRevisar ? (acoes) => aoRevisar(documento.documento_id, acoes) : undefined} />
        </div>
      )}
      {resposta.erro && <p className="erro" role="alert">{"Desculpe, algo deu errado: " + resposta.erro}</p>}
      {resposta.terminou && !resposta.erro && resposta.idDaResposta && <AvaliacaoDaResposta idDaResposta={resposta.idDaResposta} />}
    </>
  );
}

export function Mia({ visivel }: { visivel: boolean }) {
  const { perguntaPendente, limparPergunta, retomada, limparRetomada } = useNavegacao();
  const [mensagens, setMensagens] = useState<Mensagem[]>([]);
  const [texto, setTexto] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [arrastando, setArrastando] = useState(false);
  // dragenter e dragleave disparam a cada filho do chat: o contador diz quando o arraste saiu de vez
  const profundidadeDoArraste = useRef(0);
  const conversa = useRef<string | null>(null);
  const campoDoArquivo = useRef<HTMLInputElement>(null);
  const campo = useRef<HTMLInputElement>(null);
  const contador = useRef(0);

  useEffect(() => {
    if (perguntaPendente === null || !visivel) return;
    setTexto(perguntaPendente);
    campo.current?.focus();
    limparPergunta();
  }, [perguntaPendente, visivel, limparPergunta]);

  // "Continuar a conversa" do histórico (spec 186): a pergunta e a resposta voltam para o chat.
  useEffect(() => {
    if (!retomada || retomada.agente !== "mia" || !visivel) return;
    const id = ++contador.current;
    const blocos = retomada.dados.blocos ?? null;
    setMensagens((ms) => [...ms, {
      id, texto: retomada.pergunta, anexo: null,
      resposta: { ...RESPOSTA_INICIAL, agente: blocos?.agente ?? "mia", intencao: blocos?.intencao ?? null, textos: paragrafos(retomada.resposta), blocos, terminou: true },
    }]);
    limparRetomada();
    campo.current?.focus();
  }, [retomada, visivel, limparRetomada]);

  const atualizar = (id: number, mudar: (r: RespostaDaMia) => RespostaDaMia) =>
    setMensagens((ms) => ms.map((m) => (m.id === id ? { ...m, resposta: mudar(m.resposta) } : m)));

  async function abrirConversa(nova = false) {
    if (nova || !conversa.current) conversa.current = (await exigir(api.POST("/conversas"))).id;
    return conversa.current;
  }

  async function enviar(textoDaMensagem: string, anexo: File | null) {
    const id = ++contador.current;
    setMensagens((ms) => [...ms, { id, texto: textoDaMensagem, anexo: anexo ? `${anexo.name} · ${tamanhoDoArquivo(anexo.size)}` : null, resposta: RESPOSTA_INICIAL }]);
    setEnviando(true);
    const mensagem = { texto: textoDaMensagem, arquivo: anexo, mime: anexo ? mimeDoArquivo(anexo) : null, identificador: identificadorAnonimo() };
    try {
      let eventos;
      try {
        eventos = await enviarMensagem(await abrirConversa(), mensagem);
      } catch (e) {
        // A conversa vence em 24 horas: abre outra e manda de novo.
        if (!(e instanceof ProblemaDaApi && e.status === 404)) throw e;
        eventos = await enviarMensagem(await abrirConversa(true), mensagem);
      }
      for await (const evento of eventos) atualizar(id, (r) => aplicarEvento(r, evento));
    } catch (e) {
      atualizar(id, (r) => ({ ...r, erro: mensagemDoProblema(e), terminou: true }));
    } finally {
      atualizar(id, (r) => ({ ...r, terminou: true, lendo: false }));
      setEnviando(false);
    }
  }

  async function revisar(id: number, documentoId: string, acoes: AcaoNaRevisao[]) {
    const documento = await revisarDocumento(documentoId, acoes);
    atualizar(id, (r) => (r.blocos ? { ...r, blocos: { ...r.blocos, documento } } : r));
  }

  function aoEnviar(evento?: FormEvent, sugestao?: string) {
    evento?.preventDefault();
    const textoDaMensagem = (sugestao ?? texto).trim();
    const anexo = sugestao ? null : arquivo;
    const problema = problemaDoAnexo(anexo);
    if (problema) { setAviso(problema); return; }
    if (!textoDaMensagem && !anexo) { setAviso("Escreva uma mensagem ou anexe a foto de um recibo."); return; }
    setAviso(null);
    if (!sugestao) {
      setTexto("");
      setArquivo(null);
      if (campoDoArquivo.current) campoDoArquivo.current.value = "";
    }
    void enviar(textoDaMensagem, anexo);
  }

  // A foto do recibo também pode ser arrastada e solta em qualquer ponto do chat (spec 180, fase 2c).
  function aoEntrarArrastando(evento: DragEvent) {
    if (!arrastaArquivo(evento.dataTransfer)) return;
    evento.preventDefault();
    profundidadeDoArraste.current += 1;
    setArrastando(true);
  }

  function aoArrastarPorCima(evento: DragEvent) {
    if (!arrastaArquivo(evento.dataTransfer)) return;
    // sem o preventDefault o navegador abre a imagem na aba em vez de soltar aqui
    evento.preventDefault();
    evento.dataTransfer.dropEffect = "copy";
  }

  function aoSairArrastando(evento: DragEvent) {
    if (!arrastaArquivo(evento.dataTransfer)) return;
    profundidadeDoArraste.current = Math.max(0, profundidadeDoArraste.current - 1);
    if (profundidadeDoArraste.current === 0) setArrastando(false);
  }

  function aoSoltar(evento: DragEvent) {
    if (!arrastaArquivo(evento.dataTransfer)) return;
    evento.preventDefault();
    profundidadeDoArraste.current = 0;
    setArrastando(false);
    const solto = arquivoSolto(evento.dataTransfer);
    if (!solto) return;
    const problema = problemaDoAnexo(solto);
    if (problema) { setAviso(problema); return; }
    setAviso(null);
    setArquivo(solto);
    // o campo do clipe guardaria outro arquivo: limpa para valer o que foi solto
    if (campoDoArquivo.current) campoDoArquivo.current.value = "";
    campo.current?.focus();
  }

  const rolarAteOFim = (no: HTMLElement | null) => no?.scrollIntoView({ behavior: "smooth", block: "end" });

  return (
    <section id="aba-mia" className="painel" hidden={!visivel}>
      <CabecalhoDaTela gato="mia" titulo="Conversar com a Mia" nota="Escreva ou mande a foto de um recibo: a Mia chama o gato certo e confere a resposta." />
      <div className="chat" onDragEnter={aoEntrarArrastando} onDragOver={aoArrastarPorCima} onDragLeave={aoSairArrastando} onDrop={aoSoltar}>
        <div className="cartao ajuda-do-chat"><ComoFunciona chave="mia" passos={PASSOS_DA_MIA} recolherDepois visivel={visivel} /></div>
        <div id="mensagens-mia" className="mensagens" aria-live="polite">
          <div className="linha-msg"><img src="img/mia.webp" alt="" className="avatar" /><div className="msg assistente">Oi! Eu sou a Mia. Me mande a foto de um recibo, peça uma receita, tire uma dúvida sobre alimentação ou me peça para verificar se algo é verdade.</div></div>
          {mensagens.map((m, i) => (
            <div key={m.id} ref={i === mensagens.length - 1 ? rolarAteOFim : undefined}>
              <div className="msg usuario">
                {m.texto}
                {m.anexo && <span className="anexo-msg">📎 {m.anexo}</span>}
              </div>
              <div className="linha-msg" data-agente={m.resposta.agente ?? "mia"}>
                <img src={fotoDoAgente(m.resposta.agente)} alt="" className="avatar" />
                <div className={`msg assistente${m.resposta.terminou ? "" : " pensando"}`}>
                  {m.resposta.agente && m.resposta.agente !== "mia" && <span className="meta-msg quem-respondeu">{`A Mia chamou ${NOMES_DOS_AGENTES[m.resposta.agente]}`}</span>}
                  <CorpoDaResposta resposta={m.resposta} id={m.id} pergunta={m.texto} aoRevisar={(documentoId, acoes) => revisar(m.id, documentoId, acoes)} />
                </div>
              </div>
            </div>
          ))}
        </div>
        <div className="sugestoes" hidden={mensagens.length > 0}>
          {SUGESTOES_DA_MIA.map((s) => (
            <button type="button" className="sugestao" key={s} disabled={enviando} onClick={() => aoEnviar(undefined, s)}>{s}</button>
          ))}
        </div>
        {arrastando && <div className="anexo-escolhido" role="status">{MENSAGEM_DO_ARRASTE}</div>}
        {arquivo && !arrastando && (
          <div className="anexo-escolhido">
            <span>📎 {arquivo.name} · {tamanhoDoArquivo(arquivo.size)}</span>
            <button type="button" className="link" onClick={() => { setArquivo(null); if (campoDoArquivo.current) campoDoArquivo.current.value = ""; }}>tirar</button>
          </div>
        )}
        {aviso && <p className="erro" role="alert">{aviso}</p>}
        <form id="form-mia" className="form-chat" onSubmit={(e) => aoEnviar(e)}>
          <label className="botao-anexo" title="Anexar a foto de um recibo">
            <input ref={campoDoArquivo} type="file" accept={ACEITA} aria-label="Anexar a foto de um recibo" onChange={(e) => setArquivo(e.target.files?.[0] ?? null)} />
            <span aria-hidden="true">📎</span>
          </label>
          <input type="text" name="mensagem" maxLength={1000} placeholder={arquivo ? "O que quer saber da nota? (opcional)" : "Escreva para a Mia…"} autoComplete="off" value={texto} onChange={(e) => setTexto(e.target.value)} ref={campo} />
          <button type="submit" className="botao botao-redondo" aria-label="Enviar" disabled={enviando}>➤</button>
        </form>
      </div>
    </section>
  );
}
