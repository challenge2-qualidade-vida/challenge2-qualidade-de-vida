"""Conferência da anonimização das fotos, servida por `pagina_revisao.py --servir`.

Rota `/anonimizacao`: cada foto da amostra já tarjada. A pessoa arrasta o mouse sobre a
foto para desenhar uma tarja a mais (dado pessoal que o automático não pegou), pode
desfazer a última e marca "anonimização conferida". Só as fotos conferidas entram no
conjunto que vai para o DVC.
"""

import html
import json

from anonimizar_imagens import SAIDA, TARJAS, desenhar
from benchmark import carregar_amostra


def ids_validos() -> set[str]:
    return {a["id"] for a in carregar_amostra()}


def ler_tarjas(ident: str) -> dict:
    arquivo = TARJAS / f"{ident}.json"
    if not arquivo.exists():
        raise FileNotFoundError(
            f"{ident}: rode anonimizar_imagens.py antes de conferir a anonimização"
        )
    return json.loads(arquivo.read_text(encoding="utf-8"))


def gravar_tarjas(ident: str, tarjas: dict) -> None:
    (TARJAS / f"{ident}.json").write_text(json.dumps(tarjas), encoding="utf-8")


def acrescentar_tarja(ident: str, retangulo: list[float]) -> None:
    if ident not in ids_validos():
        raise KeyError(ident)
    x0, y0, x1, y1 = (float(v) for v in retangulo)
    tarjas = ler_tarjas(ident)
    tarjas.setdefault("manuais", []).append(
        [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    )
    # uma tarja nova desfaz a conferência: a foto mudou e precisa ser olhada de novo
    tarjas["conferido_por_pessoa"] = False
    gravar_tarjas(ident, tarjas)
    desenhar(ident)


def desfazer_tarja(ident: str) -> None:
    if ident not in ids_validos():
        raise KeyError(ident)
    tarjas = ler_tarjas(ident)
    if tarjas.get("manuais"):
        tarjas["manuais"].pop()
        tarjas["conferido_por_pessoa"] = False
        gravar_tarjas(ident, tarjas)
        desenhar(ident)


def liberar_area(ident: str, retangulo: list[float]) -> None:
    """Retira as tarjas automáticas com centro na área: não eram dado pessoal."""
    if ident not in ids_validos():
        raise KeyError(ident)
    x0, y0, x1, y1 = (float(v) for v in retangulo)
    tarjas = ler_tarjas(ident)
    tarjas.setdefault("liberadas", []).append(
        [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    )
    tarjas["conferido_por_pessoa"] = False
    gravar_tarjas(ident, tarjas)
    desenhar(ident)


def desfazer_liberacao(ident: str) -> None:
    if ident not in ids_validos():
        raise KeyError(ident)
    tarjas = ler_tarjas(ident)
    if tarjas.get("liberadas"):
        tarjas["liberadas"].pop()
        tarjas["conferido_por_pessoa"] = False
        gravar_tarjas(ident, tarjas)
        desenhar(ident)


def marcar_conferida(ident: str, conferida: bool) -> None:
    if ident not in ids_validos():
        raise KeyError(ident)
    tarjas = ler_tarjas(ident)
    tarjas["conferido_por_pessoa"] = conferida
    gravar_tarjas(ident, tarjas)


def foto_anonimizada(ident: str) -> bytes:
    if ident not in ids_validos():
        raise KeyError(ident)
    return (SAIDA / f"{ident}.jpg").read_bytes()


ESTILO = """
:root { --fundo:#f6f6f4; --cartao:#fff; --texto:#1d1d1b; --suave:#6b6b66; --borda:#e2e2dc;
        --sim:#2f7d4f; --nao:#b5651d; --botao:#1d1d1b; --botao-texto:#fff; }
@media (prefers-color-scheme: dark) {
  :root { --fundo:#161615; --cartao:#21211f; --texto:#ecece8; --suave:#a3a39c; --borda:#363632;
          --sim:#6cc08f; --nao:#e0a15f; --botao:#ecece8; --botao-texto:#161615; }
}
* { box-sizing:border-box; }
body { margin:0; padding:24px 16px; background:var(--fundo); color:var(--texto);
       font:15px/1.45 system-ui, sans-serif; }
main { max-width:900px; margin:0 auto; }
h1 { font-size:22px; margin:0 0 4px; }
.barra { position:sticky; top:0; z-index:2; background:var(--fundo); padding:10px 0;
         display:flex; gap:16px; flex-wrap:wrap; align-items:center; border-bottom:1px solid var(--borda); }
.progresso { font-weight:600; }
.card { background:var(--cartao); border:1px solid var(--borda); border-left:4px solid var(--nao);
        border-radius:10px; padding:16px; margin:16px 0; }
.card[data-conferida="true"] { border-left-color:var(--sim); }
.cabeca { display:flex; gap:10px; flex-wrap:wrap; align-items:center; margin-bottom:10px; }
.cabeca h2 { font-size:17px; margin:0; }
.tag { font-size:12px; padding:2px 8px; border-radius:99px; border:1px solid var(--nao); color:var(--nao); }
.card[data-conferida="true"] .tag { border-color:var(--sim); color:var(--sim); }
button { font:inherit; font-size:14px; padding:6px 14px; border-radius:6px; cursor:pointer;
         border:1px solid var(--botao); background:transparent; color:var(--texto); }
button.principal { background:var(--botao); color:var(--botao-texto); }
.card[data-conferida="true"] button.principal { background:transparent; color:var(--texto); }
.palco { position:relative; display:inline-block; max-width:100%; cursor:crosshair;
         user-select:none; touch-action:none; }
.palco img { display:block; max-width:100%; max-height:85vh; border-radius:6px; }
.selecao { position:absolute; border:2px dashed #c0392b; background:rgba(0,0,0,.45); pointer-events:none; }
body.liberar .selecao { border-color:#2f7d4f; background:rgba(47,125,79,.25); }
body.liberar .palco { cursor:cell; }
.modo { font-weight:600; }
body.so-pendentes .card[data-conferida="true"] { display:none; }
"""

SCRIPT = """
function atualizar() {
  const cards = [...document.querySelectorAll('.card')];
  const feitas = cards.filter(c => c.dataset.conferida === 'true').length;
  document.querySelector('.progresso').textContent = `${feitas} de ${cards.length} fotos conferidas`;
  for (const c of cards) {
    const sim = c.dataset.conferida === 'true';
    c.querySelector('.tag').textContent = sim ? 'anonimização conferida' : 'a conferir';
    c.querySelector('.principal').textContent = sim ? 'Desmarcar conferência' : 'Marcar anonimização conferida';
  }
}
async function enviar(url, corpo) {
  const r = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'},
                              body: JSON.stringify(corpo)});
  if (!r.ok) throw new Error(await r.text());
}
function recarregarFoto(c) {
  c.querySelector('img').src = `/anonimizada/${c.id}.jpg?v=${Date.now()}`;
}
document.addEventListener('click', async (e) => {
  const c = e.target.closest('.card'); if (!c) return;
  try {
    if (e.target.matches('.principal')) {
      const novo = c.dataset.conferida !== 'true';
      await enviar('/api/anonimizacao-conferida', {id: c.id, conferida: novo});
      c.dataset.conferida = String(novo);
    } else if (e.target.matches('.desfazer')) {
      await enviar('/api/tarja/desfazer', {id: c.id});
      c.dataset.conferida = 'false'; recarregarFoto(c);
    } else if (e.target.matches('.desfazer-liberacao')) {
      await enviar('/api/tarja/desfazer-liberacao', {id: c.id});
      c.dataset.conferida = 'false'; recarregarFoto(c);
    }
  } catch (err) { alert('Não foi possível gravar: ' + err.message); }
  atualizar();
});
// desenhar tarja: arrastar sobre a foto
for (const palco of document.querySelectorAll('.palco')) {
  const img = palco.querySelector('img');
  let inicio = null, caixa = null;
  palco.addEventListener('pointerdown', (e) => {
    const r = img.getBoundingClientRect();
    inicio = {x: e.clientX - r.left, y: e.clientY - r.top};
    caixa = document.createElement('div'); caixa.className = 'selecao'; palco.appendChild(caixa);
    palco.setPointerCapture(e.pointerId);
  });
  palco.addEventListener('pointermove', (e) => {
    if (!inicio) return;
    const r = img.getBoundingClientRect();
    const x = Math.min(Math.max(e.clientX - r.left, 0), r.width);
    const y = Math.min(Math.max(e.clientY - r.top, 0), r.height);
    Object.assign(caixa.style, {left: Math.min(x, inicio.x)+'px', top: Math.min(y, inicio.y)+'px',
      width: Math.abs(x - inicio.x)+'px', height: Math.abs(y - inicio.y)+'px'});
    caixa.dataset.fim = JSON.stringify({x, y});
  });
  palco.addEventListener('pointerup', async () => {
    if (!inicio) return;
    const fim = caixa.dataset.fim ? JSON.parse(caixa.dataset.fim) : inicio;
    const r = img.getBoundingClientRect();
    const k = img.naturalWidth / r.width;  // tela -> pixels da foto
    const ret = [inicio.x*k, inicio.y*k, fim.x*k, fim.y*k];
    inicio = null; caixa.remove();
    if (Math.abs(ret[2]-ret[0]) < 4 || Math.abs(ret[3]-ret[1]) < 4) return;  // clique solto
    const c = palco.closest('.card');
    try {
      const liberar = document.body.classList.contains('liberar');
      await enviar(liberar ? '/api/tarja/liberar' : '/api/tarja', {id: c.id, retangulo: ret});
      c.dataset.conferida = 'false'; recarregarFoto(c); atualizar();
    } catch (err) { alert('Não foi possível gravar: ' + err.message); }
  });
}
document.querySelector('#modo-liberar').addEventListener('change', (e) =>
  document.body.classList.toggle('liberar', e.target.checked));
document.querySelector('#so-pendentes').addEventListener('change', (e) =>
  document.body.classList.toggle('so-pendentes', e.target.checked));
atualizar();
"""


def montar_pagina() -> str:
    cards = []
    for anotacao in carregar_amostra():
        ident = anotacao["id"]
        try:
            conferida = bool(ler_tarjas(ident).get("conferido_por_pessoa"))
        except FileNotFoundError:
            continue
        cards.append(f"""
<section class="card" id="{ident}" data-conferida="{str(conferida).lower()}">
  <div class="cabeca"><h2>{ident}</h2><span class="tag"></span>
    <span class="suave">{html.escape(anotacao["categoria"])}</span></div>
  <div class="palco"><img src="/anonimizada/{ident}.jpg" alt="foto anonimizada {ident}"
       draggable="false"></div>
  <p><button class="principal" type="button"></button>
     <button class="desfazer" type="button">Desfazer última tarja manual</button>
     <button class="desfazer-liberacao" type="button">Desfazer última liberação</button></p>
</section>""")
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Conferência da anonimização</title><style>{ESTILO}</style></head><body><main>
<h1>Conferência da anonimização das fotos</h1>
<p>Procure em cada foto qualquer dado pessoal visível: nome, CPF (mesmo parcial),
endereço, telefone pessoal, agência e conta, chave de acesso, QR code ou código de barras.
<strong>Arraste o mouse sobre a foto</strong> para tarjar o que faltou. Se o script tarjou
algo que não é dado pessoal (item, valor, data, CNPJ da loja), ligue o <strong>modo
liberar</strong> e arraste sobre a tarja errada. Depois marque a foto como conferida. Só as
fotos conferidas vão para o DVC.
<a href="/">Voltar à revisão das anotações</a></p>
<div class="barra"><span class="progresso"></span>
  <label class="modo"><input type="checkbox" id="modo-liberar"> Modo liberar: arrastar
    retira tarjas automáticas</label>
  <label><input type="checkbox" id="so-pendentes"> Mostrar só pendentes</label></div>
{"".join(cards)}
</main><script>{SCRIPT}</script></body></html>"""
