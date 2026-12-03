// Início: o que o EconoMIA faz e quem é cada gato, como no modelo de domínio (#122).
// A Mia é o chatbot e verifica alegações, o Miau-ricio cuida das receitas, o Recibaldo lê os
// recibos e o Cifrão faz o diagnóstico financeiro (ainda sem tela: aparece como "em breve").
import { useEffect, useRef } from "react";
import { GatoVivo } from "../componentes/GatoVivo";
import { animarAbertura, animarTurma, semMovimento } from "../efeitos/animacoes";
import { useNavegacao } from "../estado/navegacao";

const TITULO = "Entenda seus gastos e aproveite o que comprou";

// Dicas para economizar na comida (#144). As do Guia vêm do capítulo 5, "Custo" (p. 109 a 112).
const DICAS: [string, string][] = [
  ["Para economizar em legumes, verduras e frutas, prefira os da safra: eles sempre têm o menor preço.", "Guia Alimentar para a População Brasileira, cap. 5"],
  ["Compre em sacolões, varejões e feiras, onde há menos intermediários, ou direto do produtor: o preço tende a ser menor.", "Guia Alimentar para a População Brasileira, cap. 5"],
  ["Comida de verdade sai mais barata: no Brasil, cozinhar com arroz, feijão, legumes, frutas e ovos custa menos do que comer industrializados prontos.", "Guia Alimentar para a População Brasileira, cap. 5"],
  ["Uma horta pequena, até em vasos, dá temperos e verduras frescos a baixo custo.", "Guia Alimentar para a População Brasileira, cap. 5"],
  ["Ovos são acessíveis e podem substituir a carne em várias refeições.", "Guia Alimentar para a População Brasileira"],
  ["Banana muito madura vira vitamina, mingau ou bolo. Não precisa ir para o lixo!", "Aproveitamento de alimentos (EconoMIA)"],
];

// A turma no formato dos atalhos: cada cartão é o gato, o que ele faz e o caminho para a tela dele,
// sem repetir os gatos em banner, atalhos e cartões (#144).
const PERSONAGENS = [
  { gato: "recibaldo", nome: "Recibaldo", papel: "Recibos", cor: "acao-azul", texto: "Lê a foto dos seus recibos, separa os itens e os valores e pede para você conferir o que ficou duvidoso. Boletos em breve.", acao: "Enviar um recibo", aba: "documento" },
  { gato: "miauricio", nome: "Miau-ricio", papel: "Receitas e alimentação", cor: "acao-laranja", texto: "Sugere receitas com o que você comprou e responde dúvidas sobre alimentação, sempre com as fontes.", acao: "Pedir uma receita", aba: "chat" },
  { gato: "mia", nome: "Mia", papel: "Conversa e verificação", cor: "acao-roxo", texto: "A cara do EconoMIA: conversa com você, chama os outros gatos, confere cada resposta e verifica alegações sobre alimentação.", acao: "Conversar com a Mia", aba: "mia" },
  { gato: "cifrao", nome: "Cifrão", papel: "Diagnóstico financeiro", cor: "acao-verde", texto: "Vai mostrar o gasto do mês por categoria, o histórico e a tendência, e comparar com a sua renda e o seu orçamento.", acao: "Ver meus gastos", aba: null },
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
  useEffect(() => turma.current ? animarTurma([...turma.current.querySelectorAll<HTMLElement>(".turma-gato")]) : undefined, []);

  return (
    <section id="aba-inicio" className="painel" hidden={!visivel}>
      <div id="palco-hero" className="hero" ref={palco}>
        <div className="hero-conteudo">
          <TituloDaAbertura />
          <p className="hero-texto">Converse com a Mia e mande a foto do recibo. Ela chama o Recibaldo para ler os itens, o Miau-ricio para sugerir receitas com o que você comprou e confere cada resposta.</p>
          {/* Os dois caminhos da demonstração: conversar e mandar um recibo (#144). */}
          <div className="hero-acoes">
            <button type="button" className="botao botao-hero" data-ir="mia" onClick={() => irPara("mia")}>Conversar com a Mia</button>
            <button type="button" className="botao botao-hero botao-hero-vazado" data-ir="documento" onClick={() => irPara("documento")}>Enviar um recibo</button>
          </div>
        </div>
        <div className="hero-palco">
          {/* O recibo em 3D (cena3d.ts) fica no lugar da Mia e da cesta (#144). */}
          <div id="ancora-recibo-hero" aria-hidden="true"></div>
        </div>
      </div>

      <div className="mascote-cartao">
        <button type="button" className="mascote" data-ir="mia" aria-label="Conversar com a Mia" onClick={() => irPara("mia")}><GatoVivo nome="mia" src="img/mia.webp" alt="Mia, a gata da EconoMIA" /><span className="humor" id="mascote" aria-hidden="true">✨</span></button>
        <div className="balao" id="balao">Oi! Eu sou a Mia. Me mande um recibo ou uma dúvida sobre alimentação, e eu chamo o gato certo.</div>
      </div>

      <section className="turma" aria-labelledby="titulo-turma">
        <h2 id="titulo-turma" className="secao">Conheça a turma e escolha por onde começar</h2>
        <p className="nota">Quatro agentes de IA, cada um com uma missão.</p>
        <div className="acoes turma-acoes" ref={turma}>
          {PERSONAGENS.map((p) => (
            <button type="button" key={p.gato} className={`acao turma-gato ${p.cor}`} data-ir={p.aba ?? undefined} disabled={!p.aba}
              onClick={() => { if (p.aba) irPara(p.aba); }}>
              <GatoVivo nome={p.gato} src={`img/${p.gato}.webp`} className="acao-gato" />
              <b>{p.acao}{!p.aba && <span className="selo-breve">Em breve</span>}</b>
              <small className="acao-quem">{p.nome} · {p.papel}</small>
              <span className="acao-texto">{p.texto}</span>
            </button>
          ))}
        </div>
      </section>

      {/* A dica e a cesta num cartão só (#144). A cesta em 3D (cena3d.ts) fica atrás do conteúdo,
          então o fundo do cartão se dissolve onde ela aparece. */}
      <div className="cartao dica-cesta">
        <div className="dica">
          <span className="dica-emoji" aria-hidden="true">💡</span>
          <div>
            <b>Dica do dia para economizar</b>
            <p id="dica-texto">{dica}</p>
            <small id="dica-fonte" className="suave">{"Fonte: " + fonte}</small>
          </div>
        </div>
        <div id="ancora-cesta-dica" className="palco-cesta-dica" aria-hidden="true"></div>
      </div>
    </section>
  );
}
