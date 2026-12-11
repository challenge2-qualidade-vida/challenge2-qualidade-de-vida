"""Configuração do backend, lida das variáveis de ambiente (e do .env) num único lugar."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

NOMES_DOS_MODELOS_DE_EMBEDDINGS = {
    "e5": "intfloat/multilingual-e5-base",
    "qwen3": "qwen3-embedding:4b",
}


class Configuracao(BaseSettings):
    """Valores de configuração. Cada campo vem da variável de ambiente de mesmo nome, em maiúsculas."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    qdrant_url: str = "http://localhost:6333"
    ollama_url: str = "http://localhost:11434"
    ollama_modelo: str = "gemma3:12b"
    ollama_contexto: int = Field(default=8192, ge=2048)
    # segundos de espera por resposta do LLM; na CPU, cinco receitas no prompt passam de 10 min
    ollama_tempo_limite: float = Field(default=1800, gt=0)
    # teto de tokens gerados por resposta, igual para todos os modelos na comparação
    ollama_saida_maxima: int = Field(default=2048, gt=0)
    modelo_embeddings: Literal["e5", "qwen3"] = "e5"
    # auto: mps no Mac com Apple Silicon, cuda se houver GPU NVIDIA, senão cpu
    dispositivo_embeddings: Literal["auto", "cpu", "mps", "cuda"] = "auto"
    # Abaixo do limiar, a resposta diz que não encontrou (RN11). Um por modelo: os scores de cada
    # modelo têm escalas diferentes. Calibrados com o `comparar` no conjunto perguntas_rag_v2.
    limiar_similaridade_e5: float = Field(default=0.845, ge=0.0, le=1.0)
    limiar_similaridade_qwen3: float = Field(default=0.620, ge=0.0, le=1.0)
    # LIMIAR_SIMILARIDADE (um só limiar) foi substituído pelos dois acima. Lido só para dar erro:
    # ignorado em silêncio, o .env antigo cairia no padrão sem aviso.
    limiar_unico_antigo: float | None = Field(
        default=None, validation_alias="limiar_similaridade", exclude=True
    )
    tolerancia_empate: float = Field(default=0.01, ge=0.0, le=1.0)
    # Verificação (spec 79): confiança mínima da análise. A confiança é o maior score entre as
    # evidências citadas; começa igual ao limiar do e5 no RAG, a calibrar com a avaliação.
    limiar_confianca_verificacao: float = Field(default=0.845, ge=0.0, le=1.0)
    # sempre disponíveis, em português e em inglês (receitas do RecipeNLG); lista provisória
    ingredientes_basicos: list[str] = ["sal", "agua", "oleo", "salt", "water", "oil"]
    # redação da resposta do Miau-ricio: prompt do Langfuse, saída estruturada (JSON com os
    # trechos usados) e segunda tentativa quando o LLM responde sem citar os trechos.
    # "resposta_com_fontes" lê o rótulo production; "resposta_com_fontes@v2", outro rótulo
    prompt_de_resposta: str = "resposta_com_fontes"
    resposta_estruturada: bool = False
    segunda_tentativa_de_citacao: bool = False
    # perguntas de calorias e nutrientes respondidas pela tabela TACO, sem o LLM (RN12, #22)
    consulta_nutricional_taco: bool = True
    # Langfuse Cloud (registro das chamadas e dos experimentos). Sem as duas chaves, nada é
    # enviado. Região US, como na visão geral da arquitetura.
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_base_url: str = "https://us.cloud.langfuse.com"
    # ambiente dos registros: separa no Langfuse o uso local, a produção e a avaliação offline
    # ponta_a_ponta: a API de teste da avaliação pela API no servidor (spec 140)
    langfuse_ambiente: Literal["local", "producao", "avaliacao", "ponta_a_ponta"] = (
        "local"
    )
    # fração do tráfego real avaliada pelos evaluators gerenciados, por conta do custo
    langfuse_amostra_juiz: float = Field(default=0.2, ge=0.0, le=1.0)
    # LLM Connection do Langfuse usada pelo juiz (ex.: deepseek). Vazio: a primeira do Gemini
    langfuse_provedor_juiz: str | None = None
    # modelo do juiz nessa conexão (ex.: deepseek-flash, gemini-3.6-flash)
    langfuse_modelo_juiz: str = "gemini-3.6-flash"
    # ambientes cujas perguntas o juiz avalia
    langfuse_ambientes_juiz: list[str] = ["producao", "local"]

    # Retreino do Miau-ricio (spec 179). `colecao_de_receitas` troca a coleção lida (ex.: uma
    # coleção nova na avaliação); `fracao_canario` é a parte das pessoas que lê o alias do
    # canário, quando ele existe. O token do GitHub abre a issue e o PR de revisão.
    colecao_de_receitas: str | None = None
    fracao_canario: float = Field(default=0.1, ge=0.0, le=1.0)
    github_repositorio: str = "challenge2-qualidade-vida/challenge2-qualidade-de-vida"
    github_token_retreino: str | None = None
    fila_retreino: str = "retreino"

    # Redis e processamento assíncrono de documentos
    redis_url: str = "redis://localhost:6379/0"
    fila_documentos: str = "documentos"

    # Entrada e armazenamento temporário de arquivos
    documentos_tamanho_maximo_bytes: int = Field(
        default=10 * 1024 * 1024,
        gt=0,
    )
    documentos_diretorio_temporario: Path = Path("/tmp/economia/documentos")

    # Estado dos documentos: expiração após conclusão ou falha
    documentos_ttl_segundos: int = Field(
        default=86400,
        gt=0,
    )

    # Leitura das fotos de notas (spec 93). Calibrados no benchmark de OCR de 29/11/2026:
    # abaixo do limite, a palavra vai para a confirmação da pessoa (RN09); com a confiança
    # média da página abaixo do limite da página, a foto é tratada como ilegível.
    limiar_confianca_leitura: float = Field(default=0.90, ge=0.0, le=1.0)
    limiar_confianca_pagina: float = Field(default=0.75, ge=0.0, le=1.0)
    # prompt do Recibaldo que monta os itens quando as regras não fecham a soma com o total
    prompt_estruturacao_itens: str = "estruturar_itens"

    # PostgreSQL (gasto do mês, RN33). Migrações em migracoes/ com o Flyway. A senha vem só
    # da variável DATABASE_URL (no compose, montada a partir de POSTGRES_PASSWORD)
    database_url: str = "postgresql+psycopg://economia@localhost:5432/economia"

    @property
    def langfuse_configurado(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)

    @field_validator("limiar_unico_antigo")
    @classmethod
    def _recusar_limiar_unico(cls, valor: float | None) -> None:
        if valor is not None:
            raise ValueError(
                "LIMIAR_SIMILARIDADE não existe mais: use LIMIAR_SIMILARIDADE_E5 e "
                "LIMIAR_SIMILARIDADE_QWEN3 (cada modelo tem a sua escala de score)"
            )

    @property
    def limiar_similaridade(self) -> float:
        """Limiar do modelo de embeddings em uso."""
        return {
            "e5": self.limiar_similaridade_e5,
            "qwen3": self.limiar_similaridade_qwen3,
        }[self.modelo_embeddings]

    @property
    def alias_da_producao(self) -> str:
        """Alias do Qdrant que a API lê na produção, quando existe (spec 179, C3)."""
        return f"{self.colecao_da_amostra(None)}_producao"

    @property
    def alias_do_canario(self) -> str:
        """Alias do Qdrant da coleção em canário (spec 179)."""
        return f"{self.colecao_da_amostra(None)}_canario"

    @property
    def nome_do_modelo_de_embeddings(self) -> str:
        """Nome completo do modelo de embeddings em uso."""
        return NOMES_DOS_MODELOS_DE_EMBEDDINGS[self.modelo_embeddings]

    @property
    def colecao(self) -> str:
        """Coleção do Qdrant do modelo em uso: uma por modelo, porque as dimensões diferem.

        `colecao_de_receitas` sobrepõe o nome: a esteira do retreino (spec 179) indexa e avalia
        uma coleção nova, e a API lê o alias da produção ou do canário.
        """
        return self.colecao_de_receitas or self.colecao_da_amostra(None)

    def colecao_da_amostra(self, amostra: int | None) -> str:
        """Coleção da base inteira ou de uma amostra fixa de receitas (ex.: _amostra400)."""
        sufixo = f"_amostra{amostra}" if amostra else ""
        return f"base_conhecimento_{self.modelo_embeddings}{sufixo}"

    @property
    def colecao_pesquisa_evidencias(self) -> str:
        """Coleção exclusiva das evidências científicas da Research Agent."""
        return f"evidencias_verificacao_{self.modelo_embeddings}"


@lru_cache
def obter_configuracao() -> Configuracao:
    """Devolve a configuração, lida uma vez por processo."""
    return Configuracao()
