// Identificador anônimo da pessoa (specs/29-observabilidade-langfuse e #93). É um UUID v4
// aleatório, sem dado pessoal (RN30), guardado no navegador. A API usa para somar o gasto do mês
// (RN33) e como pessoa (user_id) no Langfuse. Quando existir login, passa a ser o id da conta.

const CHAVE_DO_IDENTIFICADOR = "economia.identificador-anonimo";
const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

type Armazenamento = Pick<Storage, "getItem" | "setItem">;

function armazenamentoDoNavegador(): Armazenamento | null {
  try {
    return window.localStorage;
  } catch {
    return null; // janela anônima ou dados do site bloqueados
  }
}

/** Identificador anônimo guardado no navegador, criado na primeira visita. */
export function identificadorAnonimo(
  armazenamento: Armazenamento | null = armazenamentoDoNavegador(),
  gerar: () => string = () => crypto.randomUUID(),
): string {
  try {
    const guardado = armazenamento?.getItem(CHAVE_DO_IDENTIFICADOR);
    if (guardado && UUID_V4.test(guardado)) {
      return guardado;
    }
    const novo = gerar();
    armazenamento?.setItem(CHAVE_DO_IDENTIFICADOR, novo);
    return novo;
  } catch {
    return gerar(); // sem armazenamento, vale só para esta página
  }
}
