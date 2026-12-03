// "Como funciona": passos curtos no topo da tela, que a pessoa pode ocultar.
// Segue a ajuda no contexto (NN/g): visível, curta e sem tour na primeira abertura.
// Lembra só se a caixa está aberta, no próprio navegador (conveniência leve, sem dado pessoal).
// Com `recolherDepois` (telas de chat), ela abre na primeira visita e depois começa recolhida,
// para a conversa ganhar espaço, a não ser que a pessoa tenha aberto ou fechado na mão (#144).
import { useEffect, useState } from "react";
import { posicaoNoAtlas } from "../efeitos/atlas-comida";

const chaveDe = (chave: string) => `economia-como-funciona-${chave}`;
const ler = (chave: string) => { try { return localStorage.getItem(chaveDe(chave)); } catch { return null; } };
const gravar = (chave: string, valor: string) => {
  try { localStorage.setItem(chaveDe(chave), valor); } catch { /* navegação privada */ }
};

/** "aberta" e "fechada" são escolhas da pessoa; "vista" marca que a ajuda já apareceu uma vez. */
export function comecaAberta(guardado: string | null, recolherDepois: boolean): boolean {
  if (guardado === "aberta" || guardado === "fechada") return guardado === "aberta";
  return !(recolherDepois && guardado === "vista");
}

const lerAberta = (chave: string, recolherDepois: boolean) => comecaAberta(ler(chave), recolherDepois);

/** `figura` é um alimento do atlas da cena 3D (img/comida.webp) ou uma imagem de public/img sem a
 *  extensão: um gato da turma ou um ícone 3D de img/passos/, feito no Blender (ferramentas/icones-3d) (#144). */
export interface PassoDaAjuda { figura: string; titulo: string; texto: string }

function Figura({ nome }: { nome: string }) {
  const posicao = posicaoNoAtlas(nome);
  if (posicao) return <span className="passo-figura passo-alimento" aria-hidden="true" style={{ backgroundImage: "url(img/comida.webp)", backgroundPosition: posicao }} />;
  return <img className="passo-figura" src={`img/${nome}.webp`} alt="" width={44} height={44} loading="lazy" />;
}

export function ComoFunciona({ chave, passos, recolherDepois = false, visivel = true }: { chave: string; passos: PassoDaAjuda[]; recolherDepois?: boolean; visivel?: boolean }) {
  const [aberta, setAberta] = useState(() => lerAberta(chave, recolherDepois));
  // Marca que a ajuda já apareceu, só quando a tela está à vista (as telas ficam montadas escondidas).
  useEffect(() => { if (recolherDepois && visivel && ler(chave) === null) gravar(chave, "vista"); }, [chave, recolherDepois, visivel]);
  return (
    <details className="mais-opcoes como-funciona" open={aberta} onToggle={(e) => {
      const nova = (e.currentTarget as HTMLDetailsElement).open;
      if (nova === aberta) return;   // o próprio React abrindo ou fechando, sem clique da pessoa
      setAberta(nova);
      gravar(chave, nova ? "aberta" : "fechada");
    }}>
      <summary>💡 Como funciona</summary>
      <ol className="itens-lista">
        {passos.map((p, i) => (
          <li key={p.titulo} className="dica">
            <Figura nome={p.figura} />
            <p><b>{`${i + 1}. ${p.titulo}`}</b><br /><small>{p.texto}</small></p>
          </li>
        ))}
      </ol>
    </details>
  );
}
