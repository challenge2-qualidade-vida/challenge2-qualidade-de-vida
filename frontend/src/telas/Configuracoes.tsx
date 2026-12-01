// Configurações: só o que vale sem backend de conta. As preferências de busca de mercados saíram
// com o escopo novo (#122).
import { CabecalhoDaTela } from "../componentes/CabecalhoDaTela";
import { usandoLoginFalso } from "../api/transporte";

export function Configuracoes({ visivel }: { visivel: boolean }) {
  return (
    <section id="aba-config" className="painel" hidden={!visivel}>
      <CabecalhoDaTela gato="mia" titulo="Configurações" nota="O que fica guardado neste aparelho." />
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
    </section>
  );
}
