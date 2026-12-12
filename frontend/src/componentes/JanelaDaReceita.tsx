// Janela (pop-up) com a receita sugerida pelo Miau-ricio: o que a pessoa tem, o que falta, a lista
// de ingredientes marcada e o modo de preparo. Fecha no X, no Esc ou clicando fora.
import { useEffect, useRef } from "react";
import { falta, passosDoPreparo, secoesDaReceita, type SugestaoDeReceita } from "../util/receitas";

export function JanelaDaReceita({ sugestao, aoFechar }: { sugestao: SugestaoDeReceita; aoFechar: () => void }) {
  const fechar = useRef<HTMLButtonElement>(null);
  const { ingredientes, preparo } = secoesDaReceita(sugestao.receita ?? "");
  const { passos, dica } = passosDoPreparo(preparo);

  useEffect(() => {
    fechar.current?.focus();
    const aoTeclar = (e: KeyboardEvent) => { if (e.key === "Escape") aoFechar(); };
    document.addEventListener("keydown", aoTeclar);
    return () => document.removeEventListener("keydown", aoTeclar);
  }, [aoFechar]);

  const idTitulo = "titulo-janela-receita";
  return (
    <div className="fundo-janela" onClick={(e) => { if (e.target === e.currentTarget) aoFechar(); }}>
      <div className="janela-receita" role="dialog" aria-modal="true" aria-labelledby={idTitulo}>
        <div className="janela-cabecalho">
          <h2 id={idTitulo}>{sugestao.titulo}</h2>
          <button ref={fechar} type="button" className="botao-icone fechar-janela" aria-label="Fechar a receita" onClick={aoFechar}>✕</button>
        </div>

        <section className="janela-secao">
          <h3>✅ Você tem</h3>
          <ul className="chips">{sugestao.usa.map((i) => <li key={i} className="chip chip-tem">{i}</li>)}</ul>
        </section>

        <section className="janela-secao">
          <h3>{`🛒 Falta${sugestao.faltam.length ? ` (${sugestao.faltam.length})` : ""}`}</h3>
          {!sugestao.lista_completa && <p className="nota aviso-lista">A base não separa os ingredientes desta receita, então não dá para contar o que falta. Confira a lista abaixo.</p>}
          {sugestao.lista_completa && sugestao.faltam.length === 0 && <p className="nota">Nada: você tem todos os ingredientes (sal, água e óleo contam como básicos).</p>}
          {sugestao.faltam.length > 0 && <ul className="lista-falta">{sugestao.faltam.map((i) => <li key={i}>{i}</li>)}</ul>}
        </section>

        {ingredientes.length > 0 && (
          <section className="janela-secao">
            <h3>Ingredientes da receita</h3>
            <ul className="lista-ingredientes">
              {ingredientes.map((i, n) => {
                const faltando = falta(i, sugestao.faltam);
                return <li key={n} data-falta={faltando}><span aria-hidden="true">{faltando ? "🛒" : sugestao.lista_completa ? "✅" : "•"}</span> {i}</li>;
              })}
            </ul>
          </section>
        )}

        {preparo && (
          <section className="janela-secao">
            <h3>Modo de preparo</h3>
            <ol className="passos-preparo">
              {passos.map((passo, i) => <li key={i}>{passo}</li>)}
            </ol>
            {dica && <p className="dica-preparo"><span aria-hidden="true">💡 </span><b>Dica:</b> {dica}</p>}
          </section>
        )}

        <p className="nota fonte-janela">
          {"Fonte: "}{sugestao.url ? sugestao.fonte.replace(` ${sugestao.url}`, "") : sugestao.fonte}
          {sugestao.url && <> <a href={sugestao.url} target="_blank" rel="noreferrer">abrir ↗</a></>}
        </p>
      </div>
    </div>
  );
}
