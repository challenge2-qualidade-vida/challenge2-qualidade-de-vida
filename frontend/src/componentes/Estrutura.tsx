// Barra do topo e navegação (embaixo no celular, na lateral no computador).
import type { NomeDaAba } from "../efeitos/ponte";
import { useNavegacao } from "../estado/navegacao";
import { ComoUsamosSeusDados } from "./TermoDeConsentimento";

const ENGRENAGEM = "M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z";

export function BarraDoTopo({ comBotoes = true }: { comBotoes?: boolean }) {
  const { irPara } = useNavegacao();
  return (
    <header className="barra-topo">
      <button type="button" className="marca" data-ir="inicio" aria-label="EconoMIA: voltar para o início" onClick={() => comBotoes && irPara("inicio")}><img src="img/logo-gato.webp" alt="" className="marca-gato" /><img src="img/logo-nome.webp" alt="" className="marca-nome" /></button>
      {comBotoes && (
        <div className="topo-direita">
          <button type="button" className="botao-icone" data-ir="config" aria-label="Configurações" title="Configurações" onClick={() => irPara("config")}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3" /><path d={ENGRENAGEM} /></svg>
          </button>
        </div>
      )}
    </header>
  );
}

// A Mia (o chat que chama os outros gatos) e uma aba por gato com backend: o Recibaldo lê os
// recibos (aba central, com a câmera), o Miau-ricio responde sobre receitas e a Mia verifica
// alegações. O Cifrão ainda não tem tela; as configurações ficam na engrenagem do topo.
const ABAS: { aba: NomeDaAba; classe?: string; rotulo?: string; desenho: React.ReactNode; texto: React.ReactNode }[] = [
  { aba: "inicio", desenho: <path d="M3 11.5 12 4l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z" />, texto: <span>Início</span> },
  { aba: "mia", desenho: <path d="M4 5h16v11H9l-5 4z" />, texto: <span>Mia</span> },
  { aba: "documento", classe: "aba-central", rotulo: "Enviar recibo", desenho: <><path d="M4 8h3l2-3h6l2 3h3v11H4z" /><circle cx="12" cy="13" r="3.5" /></>, texto: <span className="aba-central-texto">Recibo</span> },
  { aba: "chat", desenho: <><path d="M5 11h14a7 7 0 0 1-14 0z" /><path d="M12 4v4M9 5.5l1 2.5M15 5.5l-1 2.5" /></>, texto: <span>Receitas</span> },
  { aba: "verificar", desenho: <><path d="M12 3 4 6v6c0 4.5 3.4 8.2 8 9 4.6-.8 8-4.5 8-9V6z" /><path d="m8.5 12 2.5 2.5 4.5-5" /></>, texto: <span>Verificar</span> },
];

export function NavegacaoPrincipal() {
  const { aba: atual, irPara } = useNavegacao();
  return (
    <nav className="nav-baixo" role="tablist" aria-label="Navegação principal">
      {ABAS.map(({ aba, classe, rotulo, desenho, texto }) => (
        <button key={aba} className={["aba", classe, atual === aba ? "ativa" : ""].filter(Boolean).join(" ")} data-aba={aba} role="tab" aria-selected={atual === aba} aria-label={rotulo} onClick={() => irPara(aba)}>
          <svg viewBox="0 0 24 24" aria-hidden="true">{desenho}</svg>{texto}
        </button>
      ))}
    </nav>
  );
}

export function Rodape() {
  return (
    <footer className="rodape">
      EconoMIA · Challenge 2, Residência em IA Brasília.<br />Orientação para alimentação equilibrada da população geral; não substitui nutricionista.
      <ComoUsamosSeusDados />
    </footer>
  );
}
