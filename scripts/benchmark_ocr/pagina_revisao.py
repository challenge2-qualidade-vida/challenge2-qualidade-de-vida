"""Página para conferir as anotações ao lado das fotos e marcar cada uma como revisada.

Dois modos:

- `--servir` (recomendado): sobe um servidor só em 127.0.0.1. O botão "Marcar como
  revisado" grava `revisado_por_pessoa` direto no JSON da anotação.
- sem `--servir`: gera data/benchmark_ocr/revisao.html, com as fotos embutidas, só para ler
  (um HTML aberto do disco não consegue gravar arquivos).

Nada é publicado: as fotos têm dados pessoais e ficam fora do Git.

Uso:
    .venv/bin/python pagina_revisao.py --servir       # http://127.0.0.1:8765
    .venv/bin/python pagina_revisao.py                # arquivo estático
"""

import argparse
import base64
import html
import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pagina_anonimizacao as anon
from benchmark import DADOS, RESULTADOS, carregar_amostra
from conferencia import conferir, fecha
from PIL import Image

ANOTACOES = DADOS / "anotacoes"


def reais(centavos: int | None) -> str:
    if centavos is None:
        return "—"
    # só inteiros: dinheiro nunca passa por float
    milhares = f"{centavos // 100:,}".replace(",", ".")
    return f"R$ {milhares},{centavos % 100:02d}"


def desconto(centavos: int) -> str:
    return f"− {reais(centavos)}" if centavos else "—"


def liquido(item: dict) -> str:
    if item["valor_total_centavos"] is None:
        return "—"
    return reais(item["valor_total_centavos"] - item.get("desconto_centavos", 0))


def bloco_conferencia(anotacao: dict) -> str:
    """Mostra a conta que leva dos itens ao total, para quem lê só a lista de itens."""
    conta = conferir(anotacao)
    if conta is None:
        return (
            "<p class='conta neutra'>Sem como conferir a soma: "
            "a foto não mostra todos os itens ou o total.</p>"
        )
    partes = [f"Itens {reais(conta.soma_itens)}"]
    if conta.descontos_itens:
        partes.append(f"− descontos dos itens {reais(conta.descontos_itens)}")
    if conta.desconto_documento:
        partes.append(f"− desconto da nota {reais(conta.desconto_documento)}")
    if conta.acrescimos:
        partes.append(f"+ acréscimos {reais(conta.acrescimos)}")
    resultado = f"= {reais(conta.calculado)}"
    if fecha(anotacao, conta):
        classe, fim = "ok", f"✓ fecha com o total {reais(conta.total)}"
        if conta.diferenca:
            fim += f" (diferença de {abs(conta.diferenca)} centavo de arredondamento)"
    else:
        classe = "erro"
        fim = f"✗ não fecha com o total {reais(conta.total)} (diferença {reais(abs(conta.diferenca))})"
    return f"<p class='conta {classe}'>{' '.join(partes)} {resultado} {fim}</p>"


def foto_reduzida(ident: str) -> bytes:
    with Image.open(DADOS / "normalizadas" / f"{ident}.jpg") as imagem:
        imagem.thumbnail((1100, 1600))
        buffer = io.BytesIO()
        imagem.save(buffer, "JPEG", quality=82)
    return buffer.getvalue()


def card(anotacao: dict, texto_ocr: str | None, src_foto: str) -> str:
    ident = anotacao["id"]
    campos = anotacao["campos"]
    linhas_itens = "".join(
        f"<tr><td>{html.escape(i['descricao'])}</td><td>{i['quantidade'] or '—'}</td>"
        f"<td>{i['unidade'] or '—'}</td>"
        f"<td class='num'>{reais(i['valor_total_centavos'])}</td>"
        f"<td class='num desc'>{desconto(i.get('desconto_centavos', 0))}</td>"
        f"<td class='num'>{liquido(i)}</td></tr>"
        for i in anotacao["itens"]
    )
    itens = (
        "<div class='rolavel'><table class='itens'><tr><th>Descrição</th><th>Qtd</th><th>Un</th>"
        "<th class='num'>Valor</th><th class='num'>Desconto</th>"
        f"<th class='num'>Líquido</th></tr>{linhas_itens}</table></div>{bloco_conferencia(anotacao)}"
        if linhas_itens
        else ""
    )
    obs = (
        f"<p class='obs'>{html.escape(anotacao['observacoes'])}</p>"
        if anotacao["observacoes"]
        else ""
    )
    ocr = (
        "<details><summary>Texto lido pelo OCR (anonimizado)</summary>"
        f"<pre>{html.escape(texto_ocr)}</pre></details>"
        if texto_ocr
        else ""
    )
    revisado = bool(anotacao["revisado_por_pessoa"])
    return f"""
<section class="card" id="{ident}" data-revisado="{str(revisado).lower()}">
  <img src="{src_foto}" alt="foto {ident}" loading="lazy">
  <div class="dados">
    <h2>{ident} <span class="tag">{anotacao["categoria"]}</span>
      <span class="tag estado"></span></h2>
    <p class="arquivo">data/benchmark_ocr/anotacoes/{ident}.json</p>
    <button class="alternar" type="button"></button>
    <table class="campos">
      <tr><th>Nota de compra</th><td>{"sim" if anotacao["e_nota_de_compra"] else "não"}</td></tr>
      <tr><th>Legibilidade</th><td>{anotacao["legibilidade"]}</td></tr>
      <tr><th>CNPJ</th><td>{campos["cnpj_emitente"] or "—"}</td></tr>
      <tr><th>Data</th><td>{campos["data_emissao"] or "—"}</td></tr>
      <tr><th>Total</th><td>{reais(campos["valor_total_centavos"])}</td></tr>
      <tr><th>Desconto da nota</th><td>{desconto(campos.get("descontos_documento_centavos", 0))}</td></tr>
      <tr><th>Acréscimos</th><td>{reais(campos.get("acrescimos_centavos", 0)) if campos.get("acrescimos_centavos") else "—"}</td></tr>
      <tr><th>Qtd. itens</th><td>{campos["qtd_itens"] or "—"}</td></tr>
    </table>
    {itens}{obs}{ocr}
  </div>
</section>"""


ESTILO = """
:root { --fundo:#f6f6f4; --cartao:#fff; --texto:#1d1d1b; --suave:#6b6b66; --borda:#e2e2dc;
        --sim:#2f7d4f; --nao:#b5651d; --botao:#1d1d1b; --botao-texto:#fff; }
@media (prefers-color-scheme: dark) {
  :root { --fundo:#161615; --cartao:#21211f; --texto:#ecece8; --suave:#a3a39c; --borda:#363632;
          --sim:#6cc08f; --nao:#e0a15f; --botao:#ecece8; --botao-texto:#161615; }
}
* { box-sizing: border-box; }
body { margin:0; padding:24px 16px; background:var(--fundo); color:var(--texto);
       font:15px/1.45 system-ui, sans-serif; }
main { max-width:1200px; margin:0 auto; }
h1 { font-size:22px; margin:0 0 4px; }
.barra { position:sticky; top:0; z-index:1; background:var(--fundo); padding:10px 0;
         display:flex; gap:16px; flex-wrap:wrap; align-items:center; border-bottom:1px solid var(--borda); }
.progresso { font-weight:600; }
.aviso { color:var(--nao); }
.card { display:grid; grid-template-columns:minmax(0,380px) 1fr; gap:20px; background:var(--cartao);
        border:1px solid var(--borda); border-left:4px solid var(--nao); border-radius:10px;
        padding:16px; margin:16px 0; }
.card[data-revisado="true"] { border-left-color:var(--sim); }
.card img { width:100%; border-radius:6px; }
h2 { font-size:17px; margin:0 0 4px; display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
.tag { font-size:12px; font-weight:500; padding:2px 8px; border-radius:99px; border:1px solid var(--borda);
       color:var(--suave); }
.desc { color:var(--nao); }
.rolavel { overflow-x:auto; margin-bottom:12px; } .rolavel table { margin:0; min-width:520px; }
.dados { min-width:0; }
.conta { font-size:14px; padding:8px 10px; border-radius:6px; background:var(--fundo); margin:0 0 12px; }
.conta.ok { border-left:3px solid var(--sim); }
.conta.erro { border-left:3px solid #c0392b; font-weight:600; }
.conta.neutra { color:var(--suave); }
.card .estado { color:var(--nao); border-color:var(--nao); }
.card[data-revisado="true"] .estado { color:var(--sim); border-color:var(--sim); }
.arquivo { font-family:ui-monospace, monospace; font-size:12px; color:var(--suave); margin:0 0 10px; }
.alternar { font:inherit; font-size:14px; padding:6px 14px; border-radius:6px; cursor:pointer;
            border:1px solid var(--botao); background:var(--botao); color:var(--botao-texto); margin-bottom:12px; }
.card[data-revisado="true"] .alternar { background:transparent; color:var(--texto); }
.alternar:disabled { opacity:.5; cursor:not-allowed; }
table { border-collapse:collapse; width:100%; margin-bottom:12px; font-size:14px; }
th, td { text-align:left; padding:4px 8px; border-bottom:1px solid var(--borda); }
.campos th { width:140px; color:var(--suave); font-weight:500; } .num { text-align:right; white-space:nowrap; }
.obs { color:var(--suave); font-style:italic; }
pre { white-space:pre-wrap; font-size:12px; max-height:360px; overflow:auto; background:var(--fundo);
      padding:8px; border-radius:6px; }
body.so-pendentes .card[data-revisado="true"] { display:none; }
@media (max-width:720px) { .card { grid-template-columns:1fr; } }
"""

SCRIPT = """
const servidor = location.protocol.startsWith('http');
function atualizar() {
  const cards = [...document.querySelectorAll('.card')];
  const feitos = cards.filter(c => c.dataset.revisado === 'true').length;
  document.querySelector('.progresso').textContent = `${feitos} de ${cards.length} revisadas`;
  for (const c of cards) {
    const sim = c.dataset.revisado === 'true';
    c.querySelector('.estado').textContent = sim ? 'revisado' : 'pendente';
    const b = c.querySelector('.alternar');
    b.textContent = sim ? 'Desmarcar revisão' : 'Marcar como revisado';
    b.disabled = !servidor;
  }
}
document.addEventListener('click', async (e) => {
  const b = e.target.closest('.alternar');
  if (!b) return;
  const c = b.closest('.card');
  const novo = c.dataset.revisado !== 'true';
  b.disabled = true;
  try {
    const r = await fetch('/api/revisado', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id: c.id, revisado: novo})});
    if (!r.ok) throw new Error(await r.text());
    c.dataset.revisado = String(novo);
  } catch (err) {
    alert('Não foi possível gravar: ' + err.message);
  }
  atualizar();
});
document.querySelector('#so-pendentes').addEventListener('change', (e) =>
  document.body.classList.toggle('so-pendentes', e.target.checked));
if (!servidor) document.querySelector('.aviso').hidden = false;
atualizar();
"""


def montar_pagina(motor: str, embutir_fotos: bool) -> str:
    anotacoes = carregar_amostra()
    cards = []
    for anotacao in anotacoes:
        arquivo = RESULTADOS / motor / f"{anotacao['id']}.txt"
        texto = arquivo.read_text(encoding="utf-8") if arquivo.exists() else None
        src = (
            "data:image/jpeg;base64,"
            + base64.b64encode(foto_reduzida(anotacao["id"])).decode()
            if embutir_fotos
            else f"/foto/{anotacao['id']}.jpg"
        )
        cards.append(card(anotacao, texto, src))

    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Revisão das anotações</title><style>{ESTILO}</style></head><body><main>
<h1>Revisão das anotações do benchmark de OCR</h1>
<p>Confira cada anotação com a foto. Para corrigir um valor, edite o JSON indicado no card;
depois marque como revisado. Valor do item = quantidade × preço unitário (bruto); a página mostra o desconto e o líquido, e a conta até o total.
Texto do OCR: {html.escape(motor)}.
<a href="/anonimizacao">Conferir a anonimização das fotos</a></p>
<div class="barra">
  <span class="progresso"></span>
  <label><input type="checkbox" id="so-pendentes"> Mostrar só pendentes</label>
  <span class="aviso" hidden>Página aberta do disco: para marcar, rode
    <code>pagina_revisao.py --servir</code>.</span>
</div>
{"".join(cards)}
</main><script>{SCRIPT}</script></body></html>"""


def marcar_revisado(ident: str, revisado: bool) -> None:
    ids = {a["id"] for a in carregar_amostra()}
    if ident not in ids:  # só aceita ids da amostra: evita caminho arbitrário
        raise KeyError(ident)
    caminho = ANOTACOES / f"{ident}.json"
    anotacao = json.loads(caminho.read_text(encoding="utf-8"))
    anotacao["revisado_por_pessoa"] = revisado
    caminho.write_text(
        json.dumps(anotacao, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def servir(motor: str, porta: int) -> None:
    class Manipulador(BaseHTTPRequestHandler):
        def _responder(self, codigo: int, corpo: bytes, tipo: str) -> None:
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                pagina = montar_pagina(motor, embutir_fotos=False)
                self._responder(200, pagina.encode(), "text/html; charset=utf-8")
            elif self.path == "/anonimizacao":
                self._responder(
                    200, anon.montar_pagina().encode(), "text/html; charset=utf-8"
                )
            elif self.path.startswith("/anonimizada/"):
                ident = self.path.removeprefix("/anonimizada/").split(".jpg")[0]
                try:
                    self._responder(200, anon.foto_anonimizada(ident), "image/jpeg")
                except (KeyError, FileNotFoundError):
                    self._responder(404, b"", "text/plain")
            elif self.path.startswith("/foto/") and self.path.endswith(".jpg"):
                ident = self.path.removeprefix("/foto/").removesuffix(".jpg")
                if ident not in {a["id"] for a in carregar_amostra()}:
                    self._responder(404, b"", "text/plain")
                    return
                self._responder(200, foto_reduzida(ident), "image/jpeg")
            else:
                self._responder(404, b"", "text/plain")

        def do_POST(self) -> None:
            acoes = {
                "/api/revisado": lambda d: marcar_revisado(
                    str(d["id"]), bool(d["revisado"])
                ),
                "/api/tarja": lambda d: anon.acrescentar_tarja(
                    str(d["id"]), list(d["retangulo"])
                ),
                "/api/tarja/desfazer": lambda d: anon.desfazer_tarja(str(d["id"])),
                "/api/tarja/liberar": lambda d: anon.liberar_area(
                    str(d["id"]), list(d["retangulo"])
                ),
                "/api/tarja/desfazer-liberacao": lambda d: anon.desfazer_liberacao(
                    str(d["id"])
                ),
                "/api/anonimizacao-conferida": lambda d: anon.marcar_conferida(
                    str(d["id"]), bool(d["conferida"])
                ),
            }
            if self.path not in acoes:
                self._responder(404, b"", "text/plain")
                return
            try:
                tamanho = int(self.headers.get("Content-Length", 0))
                acoes[self.path](json.loads(self.rfile.read(tamanho)))
            except (KeyError, ValueError, TypeError, FileNotFoundError) as erro:
                self._responder(400, f"pedido inválido: {erro}".encode(), "text/plain")
                return
            self._responder(200, b'{"ok": true}', "application/json")

        def log_message(self, formato: str, *args) -> None:
            pass  # sem log no terminal: as rotas têm os ids das anotações

    endereco = ("127.0.0.1", porta)
    print(f"Revisão em http://127.0.0.1:{porta}  (Ctrl+C para parar)")
    ThreadingHTTPServer(endereco, Manipulador).serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--motor", default="doctr")
    parser.add_argument("--servir", action="store_true")
    parser.add_argument("--porta", type=int, default=8765)
    args = parser.parse_args()

    if args.servir:
        servir(args.motor, args.porta)
        return
    destino = DADOS / "revisao.html"
    destino.write_text(montar_pagina(args.motor, embutir_fotos=True), encoding="utf-8")
    print(destino)


if __name__ == "__main__":
    main()
