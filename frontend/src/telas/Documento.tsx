// Tela Documento (#95): a pessoa envia a imagem ou o PDF de uma nota fiscal com uma pergunta, e o
// Recibaldo responde. Só aparece com a flag "documentos". A tela só formata o que a API devolve:
// valores em centavos com reais() (RN01) e itens para conferir pela `situacao` do item (RN09).
// O arquivo e a resposta ficam só na memória (RN15).
// A #92 responde 202 com o status "encaminhado" e a leitura roda no worker: a tela consulta
// GET /documentos/{documento_id} até a leitura terminar. A revisão (#93) vai em
// POST /documentos/{documento_id}/revisao e devolve a nota revisada com a nova resposta.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, exigir } from "../api/cliente";
import { mensagemDoProblema } from "../api/problemas";
import { CabecalhoDaTela } from "../componentes/CabecalhoDaTela";
import { ComoFunciona } from "../componentes/ComoFunciona";
import { Cronometro } from "../componentes/Cronometro";
import { GatoVivo } from "../componentes/GatoVivo";
import {
  ACEITA, PDF_DISPONIVEL, SUGESTOES_DO_RECIBO, ETAPAS, MENSAGEM_DE_DEMORA, PASSOS_DO_DOCUMENTO, acoesDaRevisao, simboloDaEtapa, acompanharDocumento, alimentoNaTela, alimentosParaConfirmar, alternarAlimento,
  avisoDaEtapa, avisoEhAlerta, etapasAlcancadas, itensDaNota, lido, mimeDoArquivo, precisaConferir, problemaDoEnvio, terminou,
  quantidade, rotuloDaCategoria, tamanhoDoArquivo, textoDoGasto, textoDoMotivo, tipoDoArquivo,
  type AcaoNaRevisao, type Decisao, type ItemDaNota, type ResultadoDoDocumento,
} from "../util/documentos";
import { dataBR, reais } from "../util/formato";
import { identificadorAnonimo } from "../util/identificadores";

type Estado =
  | { tipo: "vazio" }
  | { tipo: "enviando" }
  | { tipo: "erro"; texto: string }
  | { tipo: "pronto"; resultado: ResultadoDoDocumento; demorou?: boolean };

const consultarDocumento = (documentoId: string) =>
  exigir(api.GET("/documentos/{documento_id}", { params: { path: { documento_id: documentoId } } }));

export const revisarDocumento = (documentoId: string, itens: AcaoNaRevisao[]) =>
  exigir(api.POST("/documentos/{documento_id}/revisao", { params: { path: { documento_id: documentoId } }, body: { itens } }));

interface PropsDoResultado {
  resultado: ResultadoDoDocumento;
  demorou?: boolean;
  /** Manda a revisão à API. Sem ela (ex.: nos testes), os botões de revisão não aparecem. */
  aoRevisar?: (acoes: AcaoNaRevisao[]) => Promise<void>;
  /** Limpa o arquivo para a pessoa escolher outra foto. */
  aoTrocarFoto?: () => void;
  /** No chat da Mia: sem a lista de etapas (a leitura já terminou) e sem repetir a resposta. */
  noChat?: boolean;
  /** Quando o envio começou (Date.now()), para o cronômetro da leitura seguir o do envio. */
  inicio?: number;
}

function LinhaDoItem({ item, decisao, aoDecidir, comRevisao }: {
  item: ItemDaNota; decisao?: Decisao; aoDecidir: (d: Decisao | null) => void; comRevisao: boolean;
}) {
  const conferir = precisaConferir(item);
  const motivos = item.motivos.map(textoDoMotivo).join("; ");
  // Itens lidos com confiança alta também podem ser editados (spec 180, fase 2c).
  const editando = decisao?.acao === "corrigir";
  const editar = () => aoDecidir(editando ? null : { acao: "corrigir", descricao: item.descricao, valor: "" });
  const alimento = alimentoNaTela(item, decisao);
  // Item a conferir: a marcação vale depois de a pessoa dizer que ele está certo ou corrigi-lo.
  const podeMarcar = comRevisao && (!conferir || decisao?.acao === "confirmar" || decisao?.acao === "corrigir");
  return (
    <>
      <tr data-revisar={conferir} data-indice={item.indice} data-alimento={alimento}>
        <td>
          {podeMarcar ? (
            <button type="button" className="chip chip-alimento" data-acao="alimento" aria-pressed={alimento}
              aria-label={alimento ? `${item.descricao} é alimento: toque para desmarcar` : `Marcar ${item.descricao} como alimento`}
              title={alimento ? "Alimento: vai para a receita. Toque para desmarcar." : "Não é alimento. Toque para marcar."}
              onClick={() => aoDecidir(alternarAlimento(item, decisao))}>
              {alimento ? "🍽️" : "➕"}
            </button>
          ) : alimento && <span title="alimento" aria-label="alimento">🍽️ </span>}
          {item.descricao}
          {item.desconto_centavos > 0 && <span className="fonte">{`desconto de ${reais(item.desconto_centavos)}`}</span>}
        </td>
        <td className="num">{quantidade(item)}</td>
        <td className="num">{item.valor_total_centavos === null || item.valor_total_centavos === undefined ? "—" : reais(item.valor_total_centavos)}</td>
        <td className={conferir ? "confianca-revisar" : "confianca-alta"}>
          {conferir ? "⚠️ conferir" : "ok"}
          {conferir && motivos && <span className="fonte">{motivos}</span>}
          {!conferir && comRevisao && (
            <button type="button" className="chip" data-acao="editar" aria-pressed={editando} aria-label={`Editar ${item.descricao}`} onClick={editar}>
              ✏️ Editar
            </button>
          )}
        </td>
      </tr>
      {comRevisao && (conferir || editando) && (
        <tr className="linha-revisao" data-revisao-de={item.indice}>
          <td colSpan={4}>
            {conferir && <div className="revisao-acoes" role="group" aria-label={`O que fazer com ${item.descricao}`}>
              {(["confirmar", "corrigir", "remover"] as const).map((acao) => (
                <button
                  key={acao} type="button" className="chip" data-acao={acao} aria-pressed={decisao?.acao === acao}
                  onClick={() => aoDecidir(decisao?.acao === acao ? null : acao === "corrigir" ? { acao, descricao: item.descricao, valor: "" } : { acao })}
                >
                  {acao === "confirmar" ? "✓ Está certo" : acao === "corrigir" ? "✏️ Corrigir" : "🗑️ Remover"}
                </button>
              ))}
            </div>}
            {decisao?.acao === "corrigir" && (
              <div className="revisao-correcao">
                <label className="campo">
                  <span className="rotulo">Descrição</span>
                  <input type="text" name={`descricao-${item.indice}`} value={decisao.descricao} onChange={(e) => aoDecidir({ ...decisao, descricao: e.target.value })} />
                </label>
                <label className="campo">
                  <span className="rotulo">Valor (R$), se estiver errado</span>
                  <input type="text" inputMode="decimal" name={`valor-${item.indice}`} placeholder={item.valor_total_centavos != null ? reais(item.valor_total_centavos) : "0,00"} value={decisao.valor} onChange={(e) => aoDecidir({ ...decisao, valor: e.target.value })} />
                </label>
              </div>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

export function ResultadoDoEnvio({ resultado, demorou = false, aoRevisar, aoTrocarFoto, noChat = false, inicio }: PropsDoResultado) {
  const alcancadas = etapasAlcancadas(resultado.status);
  const aviso = demorou ? MENSAGEM_DE_DEMORA : avisoDaEtapa(resultado);
  const alerta = demorou || avisoEhAlerta(resultado.status);
  const [decisoes, setDecisoes] = useState<Record<number, Decisao>>({});
  const [enviandoRevisao, setEnviandoRevisao] = useState(false);
  const [erroDaRevisao, setErroDaRevisao] = useState<string | null>(null);
  const [recusouAlimentos, setRecusouAlimentos] = useState(false);
  // Uma resposta nova da API (outro envio ou a revisão) começa a revisão do zero.
  useEffect(() => { setDecisoes({}); setErroDaRevisao(null); setRecusouAlimentos(false); }, [resultado]);

  const nota = resultado.nota ?? null;
  const itens = itensDaNota(resultado);
  const alimentos = alimentosParaConfirmar(resultado);
  const mostrarLeitura = lido(resultado.status) && resultado.status !== "foto_ilegivel";

  async function enviarRevisao(acoes: AcaoNaRevisao[]) {
    if (!aoRevisar) return;
    setEnviandoRevisao(true);
    setErroDaRevisao(null);
    try {
      await aoRevisar(acoes);
    } catch (e) {
      setErroDaRevisao(mensagemDoProblema(e));
    } finally {
      setEnviandoRevisao(false);
    }
  }

  function revisarItens() {
    const montado = acoesDaRevisao(decisoes);
    if ("erro" in montado) setErroDaRevisao(montado.erro);
    else void enviarRevisao(montado.acoes);
  }

  const decidir = (indice: number) => (d: Decisao | null) =>
    setDecisoes((atuais) => {
      const novas = { ...atuais };
      if (d) novas[indice] = d;
      else delete novas[indice];
      return novas;
    });

  return (
    <>
      {noChat ? (aviso && resultado.status !== "foto_ilegivel" && <p className={alerta ? "erro" : "nota"} role={alerta ? "alert" : "status"}>{aviso}</p>) : <div id="etapas-documento" className="cartao">
        <h3 className="mercado-titulo">Processamento{!terminou(resultado.status) && !demorou && <Cronometro desde={inicio} />}</h3>
        <ol className="itens-lista">
          {ETAPAS.map(({ etapa, texto }) => (
            <li key={etapa} className="item" data-etapa={etapa} data-alcancada={alcancadas.includes(etapa)}>
              <span className="item-emoji" aria-hidden="true">{simboloDaEtapa(etapa, resultado.status)}</span>
              <div><span className="item-nome">{texto}</span></div>
              <span />
            </li>
          ))}
        </ol>
        {aviso && <p id="aviso-etapa" className={alerta ? "erro" : "nota"} role={alerta ? "alert" : "status"}>{aviso}</p>}
        {resultado.status === "foto_ilegivel" && aoTrocarFoto && (
          <button id="trocar-foto" type="button" className="botao-secundario largo" onClick={aoTrocarFoto}>Enviar outra foto</button>
        )}
      </div>}

      {mostrarLeitura && resultado.resposta && !noChat && (
        <div id="resposta-documento" className="cartao">
          <h3 className="mercado-titulo">Resposta do Recibaldo</h3>
          <p className="nota">{resultado.tipo === "pdf" ? "Lida do PDF" : "Lida da imagem"}</p>
          <p className="texto-resposta">{resultado.resposta}</p>
        </div>
      )}

      {alimentos.length > 0 && !recusouAlimentos && (
        <div id="confirmar-alimentos" className="cartao">
          <h3 className="mercado-titulo">Usar na receita?</h3>
          <ul className="itens-lista">
            {alimentos.map((item) => <li key={item.indice}>🍽️ {item.descricao}</li>)}
          </ul>
          {aoRevisar && (
            <div className="acoes">
              <button id="usar-alimentos" type="button" className="botao" disabled={enviandoRevisao}
                onClick={() => void enviarRevisao(alimentos.map((i) => ({ indice: i.indice, acao: "confirmar" as const })))}>
                Sim, usar na receita
              </button>
              <button id="nao-usar-alimentos" type="button" className="botao-secundario" disabled={enviandoRevisao} onClick={() => setRecusouAlimentos(true)}>Não</button>
            </div>
          )}
        </div>
      )}

      {mostrarLeitura && nota && (
        <div id="nota-documento" className="cartao">
          <h3 className="mercado-titulo">
            <span id="categoria-documento" data-categoria={nota.categoria}>{rotuloDaCategoria(nota.categoria)}</span>
            {nota.data_emissao && <span id="data-documento" className="suave">{dataBR(nota.data_emissao)}</span>}
          </h3>
          {nota.total_centavos != null && <p className="valor-total">Total da nota: <strong>{reais(nota.total_centavos)}</strong></p>}
          {nota.motivos.length > 0 && (
            <p id="motivos-documento" className="nota">⚠️ {nota.motivos.map(textoDoMotivo).join("; ")}.</p>
          )}
        </div>
      )}

      {mostrarLeitura && itens.length > 0 && (
        <div id="itens-documento" className="cartao">
          <h3 className="mercado-titulo">Itens lidos</h3>
          <div className="tabela-rolagem">
            <table className="tabela">
              <thead><tr><th>Item</th><th className="num">Quantidade</th><th className="num">Valor</th><th>Leitura</th></tr></thead>
              <tbody>
                {itens.map((item) => (
                  <LinhaDoItem key={item.indice} item={item} decisao={decisoes[item.indice]} aoDecidir={decidir(item.indice)} comRevisao={!!aoRevisar} />
                ))}
              </tbody>
            </table>
          </div>
          {itens.some(precisaConferir) && (
            <p className="nota">Os itens marcados para conferir tiveram algum problema na leitura. Confira na nota e diga se estão certos, corrija ou remova.</p>
          )}
          {aoRevisar && itens.some((i) => !precisaConferir(i)) && (
            <p className="nota">Algum item lido está errado? Use ✏️ Editar para corrigir a descrição ou o valor. Toque em 🍽️ ou ➕ para marcar o que é alimento e vai para a receita.</p>
          )}
          {erroDaRevisao && <p id="erro-revisao" className="erro" role="alert">{erroDaRevisao}</p>}
          {aoRevisar && Object.keys(decisoes).length > 0 && (
            <button id="enviar-revisao" type="button" className="botao largo" disabled={enviandoRevisao} onClick={revisarItens}>
              {enviandoRevisao ? "Enviando a revisão…" : "Enviar revisão"}
            </button>
          )}
        </div>
      )}

      {erroDaRevisao && !(mostrarLeitura && itens.length > 0) && <p className="erro" role="alert">{erroDaRevisao}</p>}

      {resultado.gasto_do_mes && (
        <div id="gasto-documento" className="cartao">
          <h3 className="mercado-titulo">💰 {textoDoGasto(resultado.gasto_do_mes).titulo}</h3>
          <p className="nota">{textoDoGasto(resultado.gasto_do_mes).detalhe}</p>
        </div>
      )}
    </>
  );
}

export function Documento({ visivel }: { visivel: boolean }) {
  const [pergunta, setPergunta] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [estado, setEstado] = useState<Estado>({ tipo: "vazio" });
  const campoDoArquivo = useRef<HTMLInputElement>(null);
  // Cada envio ganha um número: a consulta de um envio antigo para quando a pessoa envia outro ou sai.
  const envioAtual = useRef(0);
  const inicioDoEnvio = useRef(0);
  useEffect(() => () => { envioAtual.current += 1; }, []);

  async function enviar(evento?: FormEvent, texto = pergunta, doc = arquivo) {
    evento?.preventDefault();
    const aviso = problemaDoEnvio(texto, doc);
    if (aviso || !doc) {
      setEstado({ tipo: "erro", texto: aviso ?? "Escolha a foto da nota." });
      return;
    }
    const envio = ++envioAtual.current;
    const cancelado = () => envio !== envioAtual.current;
    inicioDoEnvio.current = Date.now();
    setEstado({ tipo: "enviando" });
    try {
      const resultado = await exigir(api.POST("/documentos", {
        params: { header: { "X-Identificador-Anonimo": identificadorAnonimo() } },
        // O tipo gerado descreve o multipart como texto; o corpo de verdade é montado aqui.
        body: { pergunta: texto.trim(), arquivo: doc.name },
        bodySerializer: () => {
          const f = new FormData();
          f.append("pergunta", texto.trim());
          // A API confere o MIME contra a extensão: sem o tipo do navegador, usa o da extensão.
          f.append("arquivo", doc.type ? doc : new File([doc], doc.name, { type: mimeDoArquivo(doc) ?? "" }));
          return f;
        },
      }));
      if (cancelado()) return;
      setEstado({ tipo: "pronto", resultado });
      const fim = await acompanharDocumento(resultado, {
        consultar: consultarDocumento,
        aoAtualizar: (atual) => setEstado({ tipo: "pronto", resultado: atual }),
        cancelado,
      });
      if (!cancelado() && !fim.terminou) setEstado({ tipo: "pronto", resultado: fim.resultado, demorou: true });
    } catch (e) {
      if (!cancelado()) setEstado({ tipo: "erro", texto: mensagemDoProblema(e) });
    }
  }

  async function revisar(documentoId: string, acoes: AcaoNaRevisao[]) {
    const envio = envioAtual.current;
    const resultado = await revisarDocumento(documentoId, acoes);
    if (envio === envioAtual.current) setEstado({ tipo: "pronto", resultado });
  }

  function trocarFoto() {
    envioAtual.current += 1;
    setArquivo(null);
    if (campoDoArquivo.current) campoDoArquivo.current.value = "";
    setEstado({ tipo: "vazio" });
    campoDoArquivo.current?.click();
  }

  const tipo = arquivo ? tipoDoArquivo(arquivo) : null;
  return (
    <section id="aba-documento" className="painel" hidden={!visivel}>
      <CabecalhoDaTela gato="recibaldo" titulo="Enviar recibo" nota="Envie a foto do recibo e o Recibaldo lê os itens e os valores." />
      <div className="cartao">
        <ComoFunciona chave="documento" passos={PASSOS_DO_DOCUMENTO} />
        <p className="nota">{PDF_DISPONIVEL ? "Aceita imagem (JPEG ou PNG) ou PDF" : "Aceita foto (JPEG ou PNG); a leitura de PDF vem depois"}, até 10 MB. A nota não fica guardada no aparelho.</p>
        <form id="form-documento" className="formulario" onSubmit={(e) => enviar(e)}>
          <label className="foto-cupom">
            <input ref={campoDoArquivo} type="file" name="arquivo" accept={ACEITA} onChange={(e) => {
              setArquivo(e.target.files?.[0] ?? null);
              // Arquivo novo: o erro do arquivo anterior sai da tela (#96).
              setEstado((atual) => (atual.tipo === "erro" ? { tipo: "vazio" } : atual));
            }} />
            <GatoVivo nome="recibaldo" src="img/recibaldo.webp" className="foto-gato" />
            <b>{PDF_DISPONIVEL ? "Escolher imagem ou PDF" : "Escolher a foto"}</b>
            <small id="nome-documento">{arquivo ? `${tipo === "pdf" ? "📄" : "🖼️"} ${arquivo.name} · ${tamanhoDoArquivo(arquivo.size)}` : PDF_DISPONIVEL ? "foto da nota ou PDF da NFC-e" : "foto da nota fiscal (NFC-e)"}</small>
          </label>
          <label className="campo">
            <span className="rotulo">O que você quer saber sobre a nota?</span>
            <input type="text" name="pergunta" placeholder="Ex.: o que posso cozinhar com isso e arroz?" value={pergunta} onChange={(e) => setPergunta(e.target.value)} />
          </label>
          {estado.tipo !== "pronto" && (
            <div id="exemplos-recibo" className="sugestoes" aria-label="Exemplos de perguntas sobre a nota">
              {SUGESTOES_DO_RECIBO.map((s) => (
                <button type="button" className="sugestao" key={s} aria-pressed={pergunta === s} onClick={() => setPergunta(s)}>{s}</button>
              ))}
            </div>
          )}
          <button type="submit" className="botao largo" disabled={estado.tipo === "enviando"}>Enviar</button>
        </form>
      </div>
      {estado.tipo === "enviando" && <div className="carregando" role="status">Enviando o documento…<Cronometro desde={inicioDoEnvio.current} /></div>}
      {estado.tipo === "erro" && <div id="erro-documento" className="erro" role="alert">{estado.texto}</div>}
      {estado.tipo === "pronto" && (
        <ResultadoDoEnvio
          resultado={estado.resultado}
          demorou={estado.demorou}
          aoRevisar={(acoes) => revisar(estado.resultado.documento_id, acoes)}
          aoTrocarFoto={trocarFoto}
          inicio={inicioDoEnvio.current}
        />
      )}
    </section>
  );
}
