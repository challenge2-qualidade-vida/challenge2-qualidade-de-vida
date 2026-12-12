import { useEffect, useState, useSyncExternalStore } from "react";
import { ouvirSessao, pessoaLogada, renovar } from "./autenticacao/sessao";
import { BarraDoTopo, NavegacaoPrincipal, Rodape } from "./componentes/Estrutura";
import { prepararAnimacoes } from "./efeitos/animacoes";
import { iniciarCena3d } from "./efeitos/cena3d";
import { ProvedorDeNavegacao, useNavegacao } from "./estado/navegacao";
import { consultarConsentimento } from "./api/consentimento";
import { AceiteDoTermo } from "./componentes/TermoDeConsentimento";
import { AvisosDeBusca } from "./componentes/AvisosDeBusca";
import { identificadorAnonimo } from "./util/identificadores";
import { Acesso } from "./telas/Acesso";
import { Configuracoes } from "./telas/Configuracoes";
import { Conversa } from "./telas/Conversa";
import { Documento } from "./telas/Documento";
import { Inicio } from "./telas/Inicio";
import { Mia } from "./telas/Mia";
import { Verificar } from "./telas/Verificar";

// Só as telas que o backend atende (#122): o chat da Mia, que chama os outros gatos, e uma tela
// por gato: Recibaldo (Documento), Miau-ricio (Conversa) e a verificação de alegações. O login ainda é falso (src/api/login-falso).
function Telas() {
  const { aba } = useNavegacao();
  useEffect(() => { prepararAnimacoes(); iniciarCena3d(); }, []);
  // Sem o aceite da versão atual do termo, os agentes não respondem (H6): a tela pede o aceite antes.
  const [consentimento, setConsentimento] = useState<"verificando" | "aceito" | "pendente">("verificando");
  useEffect(() => {
    consultarConsentimento(identificadorAnonimo()).then(
      (situacao) => setConsentimento(situacao.aceito ? "aceito" : "pendente"),
      () => setConsentimento("pendente"),
    );
  }, []);
  if (consentimento === "pendente") {
    return (
      <>
        <BarraDoTopo comBotoes={false} />
        <main><AceiteDoTermo aoAceitar={() => setConsentimento("aceito")} /><Rodape /></main>
      </>
    );
  }
  return (
    <>
      <BarraDoTopo />
      <main>
        <Inicio visivel={aba === "inicio"} />
        <Mia visivel={aba === "mia"} />
        <Documento visivel={aba === "documento"} />
        <Conversa visivel={aba === "chat"} />
        <Verificar visivel={aba === "verificar"} />
        <Configuracoes visivel={aba === "config"} />
        <Rodape />
      </main>
      <NavegacaoPrincipal />
      <AvisosDeBusca />
    </>
  );
}

export function App() {
  const pessoa = useSyncExternalStore(ouvirSessao, pessoaLogada);
  const [verificada, setVerificada] = useState(false);
  // Ao abrir, tenta recuperar a sessão pelo cookie de renovação.
  useEffect(() => { void renovar().finally(() => setVerificada(true)); }, []);
  return (
    <ProvedorDeNavegacao>
      <div className="app">
        {!verificada
          ? <BarraDoTopo comBotoes={false} />
          : pessoa
            ? <Telas />
            : <><BarraDoTopo comBotoes={false} /><main><Acesso /><Rodape /></main></>}
      </div>
    </ProvedorDeNavegacao>
  );
}
