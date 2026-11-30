"""Monta o conjunto anonimizado do benchmark de OCR, que é versionado pelo DVC.

Copia para data/benchmark_ocr_anonimizado/:

- imagens/<id>.jpg: só as fotos tarjadas com `conferido_por_pessoa: true`;
- anotacoes/<id>.json e amostra.json: só das fotos exportadas;
- manifesto.json: SHA-256 de cada arquivo, para ligar cada resultado do benchmark à
  versão exata do conjunto (item C4 da maturidade de LLMOps).

As fotos originais e as não conferidas nunca entram. Depois de exportar:

    dvc add data/benchmark_ocr_anonimizado
    git add data/benchmark_ocr_anonimizado.dvc data/.gitignore
    dvc push

Uso: .venv/bin/python exportar_conjunto.py
"""

import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from anonimizar_imagens import SAIDA, TARJAS
from benchmark import DADOS, carregar_amostra

DESTINO = DADOS.parent / "benchmark_ocr_anonimizado"


def sha256(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def main() -> None:
    anotacoes = carregar_amostra()
    conferidas, pendentes = [], []
    for anotacao in anotacoes:
        arquivo = TARJAS / f"{anotacao['id']}.json"
        tarjas = (
            json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
        )
        if (
            tarjas.get("conferido_por_pessoa")
            and (SAIDA / f"{anotacao['id']}.jpg").exists()
        ):
            conferidas.append(anotacao)
        else:
            pendentes.append(anotacao["id"])

    if not conferidas:
        raise SystemExit(
            "Nenhuma foto com a anonimização conferida. Confira em "
            "http://127.0.0.1:8765/anonimizacao (pagina_revisao.py --servir)."
        )

    # recomeça do zero: uma foto que perdeu a conferência não pode ficar para trás
    if DESTINO.exists():
        shutil.rmtree(DESTINO)
    (DESTINO / "imagens").mkdir(parents=True)
    (DESTINO / "anotacoes").mkdir()

    amostra_original = json.loads((DADOS / "amostra.json").read_text(encoding="utf-8"))
    ids = {a["id"] for a in conferidas}
    amostra = {
        categoria: [i for i in lista if i in ids]
        for categoria, lista in amostra_original.items()
        if any(i in ids for i in lista)
    }
    (DESTINO / "amostra.json").write_text(
        json.dumps(amostra, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for anotacao in conferidas:
        ident = anotacao["id"]
        shutil.copy2(SAIDA / f"{ident}.jpg", DESTINO / "imagens" / f"{ident}.jpg")
        shutil.copy2(
            DADOS / "anotacoes" / f"{ident}.json",
            DESTINO / "anotacoes" / f"{ident}.json",
        )

    arquivos = sorted(p for p in DESTINO.rglob("*") if p.is_file())
    manifesto = {
        "gerado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "imagens": len(conferidas),
        "fora_por_falta_de_conferencia": len(pendentes),
        "arquivos": {str(p.relative_to(DESTINO)): sha256(p) for p in arquivos},
    }
    (DESTINO / "manifesto.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"{len(conferidas)} fotos exportadas para {DESTINO}")
    if pendentes:
        print(f"{len(pendentes)} fora por falta de conferência: {' '.join(pendentes)}")


if __name__ == "__main__":
    main()
