// Ponte entre o React e os efeitos (cena 3D, gatos vivos e animações).
// Os efeitos foram escritos fora do React e ouvem eventos no `document`. A ponte guarda
// o estado que eles leem e dispara os mesmos eventos do site antigo.

export type NomeDaAba = "inicio" | "mia" | "chat" | "config" | "verificar" | "documento" | "entrar" | "cadastro";

export const ponte: { aba: NomeDaAba } = { aba: "inicio" };

export function avisarAba(aba: NomeDaAba) {
  ponte.aba = aba;
  document.dispatchEvent(new CustomEvent("economia:aba", { detail: { aba } }));
}
