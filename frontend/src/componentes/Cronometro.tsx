// Cronômetro discreto da espera: mostra há quanto tempo as IAs estão trabalhando (m:ss).
// Só visual: o texto ao lado já diz o que está acontecendo, então fica fora do leitor de tela.
import { useEffect, useState } from "react";
import { tempoDecorrido } from "../util/formato";

export function Cronometro({ desde }: { desde?: number }) {
  const [inicio] = useState(() => desde ?? Date.now());
  const [agora, setAgora] = useState(() => Date.now());
  useEffect(() => {
    const relogio = setInterval(() => setAgora(Date.now()), 1000);
    return () => clearInterval(relogio);
  }, []);
  return <span className="cronometro" aria-hidden="true">{tempoDecorrido(agora - inicio)}</span>;
}
