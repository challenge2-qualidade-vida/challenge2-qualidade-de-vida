// Tela aberta. O site troca de tela sem mudar o endereço, como o antigo (decisão em docs/decisoes.md).
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import type { components } from "../api/esquema";
import { avisarAba, type NomeDaAba } from "../efeitos/ponte";

/** Conversa do histórico que a pessoa quer continuar na tela do gato (spec 186). */
export type ConversaRetomada = components["schemas"]["MensagemDoHistorico"];

/** A tela que continua cada conversa do histórico. */
export const ABA_DA_CONVERSA: Record<ConversaRetomada["agente"], NomeDaAba> = { "miau-ricio": "chat", mia: "mia", verificacao: "verificar" };

interface Navegacao {
  aba: NomeDaAba;
  irPara: (aba: NomeDaAba) => void;
  /** Texto que a tela de receitas põe no campo ao abrir (atalhos do Início). */
  perguntaPendente: string | null;
  perguntar: (texto: string) => void;
  limparPergunta: () => void;
  /** Conversa do histórico que a tela do gato mostra ao abrir. */
  retomada: ConversaRetomada | null;
  retomar: (conversa: ConversaRetomada) => void;
  limparRetomada: () => void;
}

const Contexto = createContext<Navegacao | null>(null);

export function ProvedorDeNavegacao({ children, inicial = "inicio" }: { children: ReactNode; inicial?: NomeDaAba }) {
  const [aba, setAba] = useState<NomeDaAba>(inicial);
  const [perguntaPendente, setPergunta] = useState<string | null>(null);
  const [retomada, setRetomada] = useState<ConversaRetomada | null>(null);

  const irPara = useCallback((nome: NomeDaAba) => {
    // A tela nova precisa estar desenhada antes de voltar ao topo, como no site antigo,
    // senão a rolagem suave para no meio da página antiga.
    const trocar = () => {
      flushSync(() => setAba(nome));
      avisarAba(nome);
      window.scrollTo({ top: 0, behavior: "smooth" });
    };
    if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(trocar);
    else trocar();
  }, []);

  const perguntar = useCallback((texto: string) => {
    setPergunta(texto);
    irPara("chat");
  }, [irPara]);

  const retomar = useCallback((conversa: ConversaRetomada) => {
    setRetomada(conversa);
    irPara(ABA_DA_CONVERSA[conversa.agente]);
  }, [irPara]);
  const limparRetomada = useCallback(() => setRetomada(null), []);

  return (
    <Contexto.Provider value={{ aba, irPara, perguntaPendente, perguntar, limparPergunta: () => setPergunta(null), retomada, retomar, limparRetomada }}>
      {children}
    </Contexto.Provider>
  );
}

export function useNavegacao() {
  const valor = useContext(Contexto);
  if (!valor) throw new Error("useNavegacao fora do ProvedorDeNavegacao");
  return valor;
}
