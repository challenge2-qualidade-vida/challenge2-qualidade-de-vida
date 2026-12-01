// Início: o que o EconoMIA faz e quem é cada gato, como no modelo de domínio (#122).
// A Mia é o chatbot e verifica alegações, o Miau-ricio cuida das receitas, o Recibaldo lê os
// recibos e o Cifrão faz o diagnóstico financeiro (ainda sem tela: aparece como "em breve").
import { useEffect, useRef } from "react";
import { GatoVivo } from "../componentes/GatoVivo";
import { animarAbertura, animarTurma, semMovimento } from "../efeitos/animacoes";
import { useNavegacao } from "../estado/navegacao";

const TITULO = "Entenda seus gastos e aproveite o que comprou";

const DICAS: [string, string][] = [
  ["Arroz com feijão é uma combinação completa: as proteínas dos dois se complementam.", "Guia Alimentar para a População Brasileira"],
  ["Prefira legumes, verduras e frutas da estação e cultivados localmente.", "Guia Alimentar para a População Brasileira"],
  ["Ovos são acessíveis e podem substituir a carne em várias refeições.", "Guia Alimentar para a População Brasileira"],
  ["Banana muito madura vira vitamina, mingau ou bolo. Não precisa ir para o lixo!", "Aproveitamento de alimentos (EconoMIA)"],
  ["Prefira alimentos in natura ou minimamente processados aos ultraprocessados.", "Guia Alimentar: a regra de ouro"],
];

// Na mesma ordem do banner da turma (Mia, Recibaldo, Cifrão e Miau-ricio): cada cartão fica
// embaixo do seu gato e já leva à tela dele, sem repetir a foto nem os atalhos (#144).
const PERSONAGENS = [
  { gato: "mia", nome: "Mia", papel: "Conversa e verificação", texto: "A cara do EconoMIA: conversa com você, chama os outros gatos, confere cada resposta e verifica alegações sobre alimentação.", acao: "Conversar", aba: "mia" },
  { gato: "recibaldo", nome: "Recibaldo", papel: "Recibos", texto: "Lê a foto dos seus recibos, separa os itens e os valores e pede para você conferir o que ficou duvidoso. Boletos em breve.", acao: "Enviar um recibo", aba: "documento" },
  { gato: "cifrao", nome: "Cifrão", papel: "Diagnóstico financeiro", texto: "Mostra o gasto do mês por categoria, o histórico e a tendência, e compara com a sua renda e o seu orçamento.", acao: "Chega em breve", aba: null },
  { gato: "miauricio", nome: "Miau-ricio", papel: "Receitas e alimentação", texto: "Sugere receitas com o que você comprou e responde dúvidas sobre alimentação, sempre com as fontes.", acao: "Pedir receita", aba: "chat" },
] as const;

/** Com movimento, cada palavra fica numa caixa para entrar animada; sem movimento, o texto fica inteiro. */
function TituloDaAbertura() {
  if (semMovimento) return <h1>{TITULO}</h1>;
  const palavras = TITULO.split(/\s+/);
  return (
    <h1 aria-label={TITULO}>
      {palavras.flatMap((p, i) => {
        const caixa = <span className="palavra" aria-hidden="true" key={i}><span>{p}</span></span>;
        return i ? [" ", caixa] : [caixa];
      })}
    </h1>
  );
}

export function Inicio({ visivel }: { visivel: boolean }) {
  const { irPara } = useNavegacao();
  const palco = useRef<HTMLDivElement>(null);
  const turma = useRef<HTMLDivElement>(null);
  const [dica, fonte] = DICAS[new Date().getDate() % DICAS.length];

  useEffect(() => (palco.current ? animarAbertura(palco.current) : undefined), []);
  useEffect(() => turma.current ? animarTurma([...turma.current.querySelectorAll<HTMLElement>(".personagem")]) : undefined, []);

  return (
    <section id="aba-inicio" className="painel" hidden={!visivel}>
      <div id="palco-hero" className="hero" ref={palco}>
        <div className="hero-conteudo">
          <TituloDaAbertura />
          <p className="hero-texto">Converse com a Mia e mande a foto do recibo. Ela chama o Recibaldo para ler os itens, o Miau-ricio para sugerir receitas com o que você comprou e confere cada resposta.</p>
          <button type="button" className="botao botao-hero" data-ir="mia" onClick={() => irPara("mia")}>Conversar com a Mia</button>
        </div>
        <div className="hero-palco">
          <GatoVivo nome="mia" src="img/gatos3d/mia.webp" alt="Mia, a gata da EconoMIA" className="hero-gato" />
          <div id="ancora-cesta-hero" aria-hidden="true"></div>
        </div>
      </div>

      <div className="mascote-cartao">
        <button type="button" className="mascote" data-ir="mia" aria-label="Conversar com a Mia" onClick={() => irPara("mia")}><GatoVivo nome="mia" src="img/mia.webp" alt="Mia, a gata da EconoMIA" /><span className="humor" id="mascote" aria-hidden="true">✨</span></button>
        <div className="balao" id="balao">Oi! Eu sou a Mia. Me mande um recibo ou uma dúvida sobre alimentação, e eu chamo o gato certo.</div>
      </div>

      <section className="cartao turma" aria-labelledby="titulo-turma">
        <div className="turma-banner"><img src="img/turma.webp" alt="Mia, Recibaldo, Cifrão e Miau-ricio juntos" /></div>
        <h2 id="titulo-turma">Conheça a turma e escolha por onde começar</h2>
        <p className="nota">Quatro agentes de IA, cada um com uma missão.</p>
        <div className="personagens" ref={turma}>
          {PERSONAGENS.map((p) => (
            <article className="personagem" key={p.gato}>
              <h3>{p.nome}</h3>
              <span className="papel">{p.papel}</span>
              <p>{p.texto}</p>
              {p.aba
                ? <button type="button" className="botao-secundario personagem-acao" data-ir={p.aba} onClick={() => irPara(p.aba)}>{p.acao}</button>
                : <button type="button" className="botao-secundario personagem-acao" disabled>{p.acao}</button>}
            </article>
          ))}
        </div>
      </section>

      <div className="cartao dica">
        <span className="dica-emoji" aria-hidden="true">💡</span>
        <div>
          <b>Dica do dia</b>
          <p id="dica-texto">{dica}</p>
          <small id="dica-fonte" className="suave">{"Fonte: " + fonte}</small>
        </div>
      </div>
    </section>
  );
}
