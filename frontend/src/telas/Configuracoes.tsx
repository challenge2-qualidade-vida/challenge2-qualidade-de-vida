// Configurações: só o que vale sem backend de conta. As preferências de busca de mercados saíram
// com o escopo novo (#122).
import { useState, useSyncExternalStore } from "react";
import { CabecalhoDaTela } from "../componentes/CabecalhoDaTela";
import { HistoricoDeConversas } from "../componentes/HistoricoDeConversas";
import { usandoLoginFalso } from "../api/transporte";
import { revogarConsentimento } from "../api/consentimento";
import { mensagemDoProblema } from "../api/problemas";
import { identificadorAnonimo } from "../util/identificadores";
import { ouvirSessao, pessoaLogada, sair } from "../autenticacao/sessao";

export function Configuracoes({ visivel }: { visivel: boolean }) {
  const [erro, setErro] = useState<string | null>(null);
  const pessoa = useSyncExternalStore(ouvirSessao, pessoaLogada);
  async function revogar() {
    setErro(null);
    try {
      await revogarConsentimento(identificadorAnonimo());
      location.reload(); // sem o aceite, a tela pede o termo de novo
    } catch (e) {
      setErro(mensagemDoProblema(e));
    }
  }
  return (
    <section id="aba-config" className="painel" hidden={!visivel}>
      <CabecalhoDaTela gato="mia" titulo="Configurações" nota="O que fica guardado neste aparelho." />
      {pessoa && (
        <div className="cartao">
          <h2>👤 Sua conta</h2>
          <p className="nota">Você entrou como {pessoa.nome} ({pessoa.email}).</p>
          <button type="button" id="cfg-sair" className="botao-secundario largo" onClick={() => void sair()}>Sair da conta</button>
        </div>
      )}
      <div className="cartao">
        <h2>🔒 Seus dados</h2>
        <p className="nota">
          Este navegador guarda só um identificador anônimo (sem nome, e-mail ou CPF), que liga os seus recibos ao gasto do mês.
          As fotos dos recibos são apagadas depois da leitura.
          {usandoLoginFalso && " O login ainda é de demonstração: qualquer e-mail e senha entram, e nada da conta vai para o servidor."}
        </p>
        <button type="button" id="cfg-apagar" className="botao-secundario largo" onClick={() => {
          try { localStorage.clear(); sessionStorage.clear(); } catch { /* nada guardado */ }
          location.reload();
        }}>Apagar meus dados deste aparelho</button>
      </div>
      {visivel && <HistoricoDeConversas />}
      <div className="cartao">
        <h2>📄 Termo de consentimento</h2>
        <p className="nota">
          Você aceitou o termo para usar o EconoMIA. Ao revogar, os gatos deixam de responder até você aceitar de novo,
          e nada novo é registrado.
        </p>
        {erro && <p className="erro" role="alert">{erro}</p>}
        <button type="button" id="cfg-revogar" className="botao-secundario largo" onClick={() => void revogar()}>Revogar o consentimento</button>
      </div>
    </section>
  );
}
