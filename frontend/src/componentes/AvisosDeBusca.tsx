// Aviso das buscas de receitas que terminaram (RN26, spec 186), em qualquer tela. O app consulta
// as buscas da pessoa a cada 30 segundos (e na hora, quando um 👎 abre uma busca). Ao abrir o
// aviso, as receitas aparecem em cartões que abrem a receita completa, com a fonte (RN10).
import { useCallback, useEffect, useState } from "react";
import { listarBuscas, marcarBuscaVista, type BuscaDeReceitas } from "../api/buscas";
import { EVENTO_BUSCA_ABERTA, INTERVALO_DAS_BUSCAS_MS, buscasParaAvisar, tituloDoAviso } from "../util/buscas";
import { identificadorAnonimo } from "../util/identificadores";
import { CartoesDeReceita } from "./RespostaDoMiauricio";

export function AvisosDeBusca() {
  const [avisos, setAvisos] = useState<BuscaDeReceitas[]>([]);
  const [aberta, setAberta] = useState<BuscaDeReceitas | null>(null);

  const consultar = useCallback(async () => {
    if (document.hidden) return;
    try {
      setAvisos(buscasParaAvisar(await listarBuscas(identificadorAnonimo())));
    } catch {
      // sem a API, o aviso espera a próxima consulta
    }
  }, []);

  useEffect(() => {
    void consultar();
    const relogio = setInterval(() => void consultar(), INTERVALO_DAS_BUSCAS_MS);
    const aoAbrir = () => void consultar();
    window.addEventListener(EVENTO_BUSCA_ABERTA, aoAbrir);
    document.addEventListener("visibilitychange", aoAbrir);
    return () => {
      clearInterval(relogio);
      window.removeEventListener(EVENTO_BUSCA_ABERTA, aoAbrir);
      document.removeEventListener("visibilitychange", aoAbrir);
    };
  }, [consultar]);

  function fechar(busca: BuscaDeReceitas) {
    setAberta(null);
    setAvisos((atuais) => atuais.filter((b) => b.id !== busca.id));
    void marcarBuscaVista(busca.id, identificadorAnonimo()).catch(() => undefined);
  }

  return (
    <>
      {avisos.length > 0 && !aberta && (
        <div className="avisos-de-busca" role="status" aria-live="polite">
          {avisos.map((busca) => (
            <div key={busca.id} className="cartao aviso-de-busca">
              <p><b>{tituloDoAviso(busca)}</b></p>
              <div className="acoes">
                <button type="button" className="botao" onClick={() => setAberta(busca)}>{busca.situacao === "concluida" ? "Ver receitas" : "Ver"}</button>
                <button type="button" className="botao-secundario" onClick={() => fechar(busca)}>Fechar</button>
              </div>
            </div>
          ))}
        </div>
      )}
      {aberta && (
        <div className="fundo-janela" onClick={(e) => { if (e.target === e.currentTarget) fechar(aberta); }}>
          <div className="janela-receita" role="dialog" aria-modal="true" aria-labelledby="titulo-busca">
            <div className="janela-cabecalho">
              <h2 id="titulo-busca">{tituloDoAviso(aberta)}</h2>
              <button type="button" className="botao-icone fechar-janela" aria-label="Fechar" onClick={() => fechar(aberta)}>✕</button>
            </div>
            {aberta.situacao === "concluida"
              ? <>
                <p className="nota aviso-lista">{aberta.aviso}</p>
                <CartoesDeReceita receitas={aberta.receitas} aviso={aberta.aviso} />
              </>
              : <p className="nota">Não encontrei receitas nos sites de receitas agora. Prefiro não inventar uma receita: tente de novo mais tarde ou com outros alimentos.</p>}
          </div>
        </div>
      )}
    </>
  );
}
