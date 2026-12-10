"""Infraestrutura da leitura de notas: OCR, gasto no PostgreSQL e o worker (spec 93).

Os modelos de OCR e o banco são trocados por dublês: os testes não baixam pesos nem
precisam de PostgreSQL.
"""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

from economia.leitura_documentos.aplicacao.ler_nota_fiscal import ResultadoDaLeitura
from economia.leitura_documentos.dominio.nota_fiscal import MecanismoDeLeitura, NotaLida
from economia.leitura_documentos.infraestrutura import ocr
from economia.leitura_documentos.infraestrutura.repositorio_gastos_postgres import (
    RepositorioDeGastosPostgres,
)
from economia.worker import processar_documento as worker

# --- OCR -----------------------------------------------------------------------------


def test_montar_linhas_agrupa_pela_altura_e_ordena_por_x():
    leitura = ocr.montar_linhas(
        [
            (10.0, 8.0, 200.0, "5,46", 0.99),
            (11.0, 8.0, 10.0, "TOMATE", 0.97),
            (30.0, 8.0, 10.0, "CEBOLA", 0.80),
        ]
    )
    assert [linha.texto for linha in leitura.linhas] == ["TOMATE 5,46", "CEBOLA"]
    assert leitura.linhas[0].confianca == 0.97
    assert leitura.linhas[0].palavras == (("TOMATE", 0.97), ("5,46", 0.99))
    assert round(leitura.confianca_media, 2) == 0.92
    assert ocr.montar_linhas([]).confianca_media is None


def _foto(tmp_path: Path) -> Path:
    caminho = tmp_path / "nota.jpg"
    Image.new("RGB", (40, 20), "white").save(caminho)
    return caminho


def _palavra(valor, confianca, geometria=((0.1, 0.1), (0.3, 0.2))):
    return SimpleNamespace(value=valor, confidence=confianca, geometry=geometria)


class DocTRFalso:
    """Lê bem só a página na rotação 1 (foto deitada)."""

    def __init__(self) -> None:
        self.formatos = []

    def __call__(self, paginas):
        pagina = paginas[0]
        self.formatos.append(pagina.shape[:2])
        rotacao_certa = len(self.formatos) == 2
        confianca = 0.98 if rotacao_certa else 0.30
        palavras = [_palavra("TOMATE", confianca), _palavra("ITALIA", confianca)]
        linha = SimpleNamespace(words=palavras)
        return SimpleNamespace(
            pages=[SimpleNamespace(blocks=[SimpleNamespace(lines=[linha])])]
        )


def test_doctr_escolhe_a_rotacao_de_maior_confianca(tmp_path, monkeypatch):
    modelo = DocTRFalso()
    monkeypatch.setattr(ocr, "_modelo_doctr", lambda: modelo)
    lida = ocr.LeitorDocTR().ler(_foto(tmp_path))
    assert len(modelo.formatos) == 4  # leu nas 4 rotações
    assert lida.leitura.linhas[0].texto == "TOMATE ITALIA"
    assert lida.leitura.confianca_media == 0.98
    assert lida.pagina.shape[:2] == (40, 20)  # a página girada 90°


def test_doctr_para_cedo_quando_a_foto_esta_reta(tmp_path, monkeypatch):
    class Reto(DocTRFalso):
        def __call__(self, paginas):
            self.formatos.append(paginas[0].shape[:2])
            palavras = [_palavra(f"PALAVRA{i}", 0.97) for i in range(20)]
            linha = SimpleNamespace(words=palavras)
            return SimpleNamespace(
                pages=[SimpleNamespace(blocks=[SimpleNamespace(lines=[linha])])]
            )

    modelo = Reto()
    monkeypatch.setattr(ocr, "_modelo_doctr", lambda: modelo)
    ocr.LeitorDocTR().ler(_foto(tmp_path))
    assert len(modelo.formatos) == 1


def test_rapidocr_le_a_pagina_desvirada(monkeypatch):
    resultado = SimpleNamespace(
        boxes=[
            [[0, 0], [50, 0], [50, 10], [0, 10]],
            [[60, 1], [90, 1], [90, 11], [60, 11]],
        ],
        txts=["CNPJ.02.660.007/0001-65", "LTDA"],
        scores=[0.99, 0.95],
    )
    monkeypatch.setattr(ocr, "_modelo_rapidocr", lambda: lambda pagina: resultado)
    leitura = ocr.LeitorRapidOCR().ler_pagina(np.zeros((20, 100, 3), dtype=np.uint8))
    assert leitura.linhas[0].texto == "CNPJ.02.660.007/0001-65 LTDA"
    assert leitura.mecanismo is MecanismoDeLeitura.OCR_FALLBACK

    vazio = SimpleNamespace(boxes=None, txts=None, scores=None)
    monkeypatch.setattr(ocr, "_modelo_rapidocr", lambda: lambda pagina: vazio)
    assert ocr.LeitorRapidOCR().ler_pagina(None).linhas == ()


# --- gasto do mês no PostgreSQL ------------------------------------------------------


class EngineFalso:
    def __init__(self) -> None:
        self.comandos = []

    def begin(self):
        engine = self

        class Conexao:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, comando):
                engine.comandos.append(comando)
                return SimpleNamespace(scalar_one=lambda: 7212)

        return Conexao()


def test_gasto_soma_com_upsert():
    engine = EngineFalso()
    repositorio = RepositorioDeGastosPostgres(engine)
    acumulado = repositorio.somar(
        "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c", "2026-11", "mercado", 3606
    )
    assert acumulado == 7212
    sql = str(engine.comandos[0].compile(dialect=_postgres()))
    assert "ON CONFLICT" in sql
    assert "gasto_do_mes.valor_centavos +" in sql


def test_gasto_recusa_identificador_fora_do_padrao():
    import pytest

    with pytest.raises(ValueError):
        RepositorioDeGastosPostgres(EngineFalso()).somar("x", "2026-11", "mercado", 1)


def test_repositorio_criado_pela_url():
    repositorio = RepositorioDeGastosPostgres.criar(
        "postgresql+psycopg://u@localhost/db"
    )
    assert repositorio._engine.url.database == "db"


def _postgres():
    from sqlalchemy.dialects import postgresql

    return postgresql.dialect()


# --- worker -------------------------------------------------------------------------


def test_processar_imagem_devolve_o_estado_final(monkeypatch, tmp_path):
    class Caso:
        def executar(
            self,
            caminho,
            pergunta,
            identificador,
            documento_id=None,
        ):
            self.chamada = (
                caminho,
                pergunta,
                identificador,
                documento_id,
            )
            return ResultadoDaLeitura(
                "concluido",
                NotaLida(itens=[]),
                "resumo",
                "Li uma nota",
                ["ARROZ"],
                None,
            )

    caso = Caso()
    monkeypatch.setattr(worker, "_caso_ler_nota", lambda: caso)

    arquivo = {
        "documento_id": "d1",
        "pergunta": "quanto gastei?",
        "caminho_arquivo": tmp_path / "x.jpg",
        "tipo": "imagem",
        "identificador": "pessoa",
    }

    estado = worker.processar_imagem(arquivo)

    assert caso.chamada == (
        arquivo["caminho_arquivo"],
        "quanto gastei?",
        "pessoa",
        "d1",
    )
    assert estado["status"] == "concluido"
    assert estado["resposta"] == "Li uma nota"
    assert estado["nota"]["itens"] == []


def test_responder_miau_ricio_com_e_sem_resultado(monkeypatch):
    sem = SimpleNamespace(encontrou=False, texto="Não encontrei", trechos=())
    assert (
        worker.ResponderMiauRicio(
            lambda: SimpleNamespace(responder=lambda p: sem)
        ).responder("x")
        is None
    )

    sem_trechos = SimpleNamespace(encontrou=True, texto="Receita", trechos=())
    responder = worker.ResponderMiauRicio(
        lambda: SimpleNamespace(responder=lambda p: sem_trechos)
    )
    assert responder.responder("x") == "Receita"

    monkeypatch.setattr(
        "economia.receitas.aplicacao.responder_pergunta.formatar_fonte",
        lambda trecho: "Guia alimentar (2014)",
    )
    com_fontes = SimpleNamespace(encontrou=True, texto="Receita", trechos=("t",))
    responder = worker.ResponderMiauRicio(
        lambda: SimpleNamespace(responder=lambda p: com_fontes)
    )
    assert responder.responder("x") == "Receita\n\nFontes:\n- Guia alimentar (2014)"


def test_sem_postgres_o_gasto_fica_de_fora(monkeypatch):
    def quebrar(url):
        raise RuntimeError("sem banco")

    monkeypatch.setattr(RepositorioDeGastosPostgres, "criar", staticmethod(quebrar))
    assert worker._repositorio_de_gastos(SimpleNamespace(database_url="x")) is None
