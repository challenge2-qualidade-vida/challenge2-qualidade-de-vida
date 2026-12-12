// Resposta do Miau-ricio (spec 24 e spec 186): o texto com as citações [n] ligadas às fontes
// (RN10), as receitas citadas e as sugestões em cartões que abrem a receita completa, o que
// falta em cada receita e a lista de fontes. Usada nas telas da Mia e de Receitas e no histórico.
import { useState } from "react";
import type { components } from "../api/esquema";
import { paragrafos, separarCitacoes, separarNegrito } from "../util/citacoes";
import { resumoDoQueFalta, type SugestaoDeReceita } from "../util/receitas";
import { JanelaDaReceita } from "./JanelaDaReceita";

export type RespostaDaPergunta = components["schemas"]["RespostaDaPergunta"];

/** Cartões que abrem cada receita numa janela; `aviso` vai junto na janela. */
export function CartoesDeReceita({ receitas, aviso }: { receitas: SugestaoDeReceita[]; aviso?: string }) {
  const [aberta, setAberta] = useState<SugestaoDeReceita | null>(null);
  if (!receitas.length) return null;
  return (
    <>
      <ul className="sugestoes-de-receita">
        {receitas.map((s) => (
          <li key={`${s.numero ?? ""}-${s.titulo}`}>
            <button type="button" className="cartao-sugestao" onClick={() => setAberta(s)} aria-haspopup="dialog">
              <b>{s.numero ? `[${s.numero}] ${s.titulo}` : s.titulo}</b>
              {s.comparada !== false && s.usa.length > 0 && <span className="tem">{`✅ Você tem: ${s.usa.join(", ")}`}</span>}
              {s.comparada !== false && <span className={s.lista_completa ? "falta" : "falta incerta"}>{`🛒 ${resumoDoQueFalta(s)}`}</span>}
              <span className="ver-receita">Ver a receita completa →</span>
            </button>
          </li>
        ))}
      </ul>
      {aberta && <JanelaDaReceita sugestao={aberta} aviso={aviso} aoFechar={() => setAberta(null)} />}
    </>
  );
}

/** Texto da resposta com as citações [n] ligadas às fontes da mesma mensagem. */
export function TextoComFontes({ resposta, id }: { resposta: RespostaDaPergunta; id: number | string }) {
  const [aberta, setAberta] = useState<SugestaoDeReceita | null>(null);
  const numeros = new Set(resposta.fontes.map((f) => f.numero));
  const sugestoes = resposta.sugestoes ?? [];
  const receitas = resposta.receitas ?? [];
  const receitaDaFonte = (numero: number) => receitas.find((r) => r.numero === numero);
  // com sugestões, o texto traz a frase do "não encontrei" e a mesma lista; a lista vem dos dados
  const textos = sugestoes.length ? paragrafos(resposta.texto).slice(0, 1) : paragrafos(resposta.texto);
  return (
    <>
      {textos.map((paragrafo, i) => (
        <p key={i} className="paragrafo-resposta">
          {separarCitacoes(paragrafo, numeros).map((parte, j) => {
            if (parte.tipo === "texto") {
              return separarNegrito(parte.valor).map((pedaco, k) => (pedaco.negrito ? <b key={`${j}-${k}`}>{pedaco.valor}</b> : <span key={`${j}-${k}`}>{pedaco.valor}</span>));
            }
            const receita = receitaDaFonte(parte.numero);
            // a citação de uma receita abre a receita; a de uma orientação leva à fonte
            return receita
              ? <a key={j} className="citacao" href={`#fonte-${id}-${parte.numero}`} onClick={(e) => { e.preventDefault(); setAberta(receita); }}>[{parte.numero}]</a>
              : <a key={j} className="citacao" href={`#fonte-${id}-${parte.numero}`}>[{parte.numero}]</a>;
          })}
        </p>
      ))}
      <CartoesDeReceita receitas={receitas.length ? receitas : sugestoes} />
      {aberta && <JanelaDaReceita sugestao={aberta} aoFechar={() => setAberta(null)} />}

      {resposta.faltando.length > 0 && !receitas.length && (
        <div className="faltando">
          <b>Ingredientes que faltam</b>
          <ul>{resposta.faltando.map((f) => <li key={f.receita}>{`${f.receita}: ${f.ingredientes.length ? f.ingredientes.join(", ") : "nada falta"}`}</li>)}</ul>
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
