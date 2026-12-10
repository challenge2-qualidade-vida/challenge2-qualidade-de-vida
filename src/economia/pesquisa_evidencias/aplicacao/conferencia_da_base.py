"""Conferência da base de evidências (spec 140): manifesto, PDFs, licenças e índice.

Funções determinísticas sobre dados já lidos. A leitura dos arquivos e do Qdrant fica na
infraestrutura e na linha de comando.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from economia.compartilhado.conferencia import Conferencia, Problema

CAMPOS_OBRIGATORIOS = ("arquivo", "titulo", "instituicao", "url")
AVISO_SEM_PDFS = (
    "Os PDFs da base não estão nesta máquina: rode `dvc pull` para conferir os arquivos "
    "(docs/processo/dados-dvc.md). Conferi só o manifesto e as licenças."
)


@dataclass(frozen=True)
class DocumentoIndexado:
    """Pontos de um arquivo na coleção do Qdrant e os hashes gravados neles."""

    pontos: int
    hashes: frozenset[str]


def _tem_licenca(arquivo: str, licencas: Mapping[str, str]) -> bool:
    """A licença cita o nome do PDF, ou o arquivo de licença tem o mesmo nome do PDF."""
    caminho = PurePosixPath(arquivo)
    for nome, texto in licencas.items():
        if PurePosixPath(nome).stem == caminho.stem:
            return True
        if caminho.name in texto or caminho.stem in texto:
            return True
    return False


def conferir_manifesto(
    fontes: Sequence[Mapping],
    licencas: Mapping[str, str],
    pdfs_locais: Collection[str] | None,
) -> Conferencia:
    """O `fontes.json` contra os PDFs (caminhos relativos à base) e as licenças.

    `pdfs_locais` vazio ou `None` quer dizer que os PDFs não foram baixados do DVC: vira aviso,
    não problema (regra 6).
    """
    conferencia = Conferencia()
    vistos: set[str] = set()
    for fonte in fontes:
        arquivo = str(fonte.get("arquivo") or "").strip()
        item = arquivo or str(fonte.get("titulo") or "fonte sem arquivo")
        faltando = [
            c for c in CAMPOS_OBRIGATORIOS if not str(fonte.get(c) or "").strip()
        ]
        if faltando:
            conferencia.problemas.append(
                Problema("campo_vazio", item, f"sem {', '.join(faltando)}")
            )
        if not arquivo:
            continue
        if arquivo in vistos:
            conferencia.problemas.append(
                Problema("duplicado", arquivo, "aparece mais de uma vez no fontes.json")
            )
        vistos.add(arquivo)
        if not _tem_licenca(arquivo, licencas):
            conferencia.problemas.append(
                Problema(
                    "sem_licenca", arquivo, "nenhuma licença em evidencias-licencas/"
                )
            )

    if not pdfs_locais:
        conferencia.avisos.append(AVISO_SEM_PDFS)
        return conferencia
    for arquivo in sorted(vistos - set(pdfs_locais)):
        conferencia.problemas.append(
            Problema(
                "arquivo_ausente", arquivo, "está no fontes.json, mas o PDF não existe"
            )
        )
    for arquivo in sorted(set(pdfs_locais) - vistos):
        conferencia.problemas.append(
            Problema(
                "sem_entrada", arquivo, "o PDF existe, mas não está no fontes.json"
            )
        )
    return conferencia


def conferir_indice(
    fontes: Sequence[Mapping], indexados: Mapping[str, DocumentoIndexado]
) -> Conferencia:
    """A coleção do Qdrant contra o manifesto: cada fonte indexada, e nada fora dele.

    O hash gravado no índice é o do texto extraído do PDF, e não o do arquivo: comparar com o
    PDF local pediria extrair tudo de novo. A conferência aponta só pontos de versões
    diferentes do mesmo arquivo na coleção.
    """
    conferencia = Conferencia()
    no_manifesto = {str(f.get("arquivo")) for f in fontes if f.get("arquivo")}
    for arquivo in sorted(no_manifesto - set(indexados)):
        conferencia.problemas.append(
            Problema(
                "nao_indexado",
                arquivo,
                "está no fontes.json, mas não tem pontos na coleção",
            )
        )
    for arquivo in sorted(set(indexados) - no_manifesto):
        conferencia.problemas.append(
            Problema(
                "fora_do_manifesto",
                arquivo,
                f"{indexados[arquivo].pontos} pontos na coleção, mas não está no fontes.json",
            )
        )
    for arquivo, indexado in sorted(indexados.items()):
        if len(indexado.hashes) > 1:
            conferencia.problemas.append(
                Problema(
                    "versoes_misturadas",
                    arquivo,
                    f"pontos de {len(indexado.hashes)} versões diferentes do texto",
                )
            )
    return conferencia
