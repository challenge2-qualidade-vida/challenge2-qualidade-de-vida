"""Dublês dos agentes e da memória para os testes do chat da Mia."""

import uuid


class MemoriaEmDicionario:
    def __init__(self) -> None:
        self.dados: dict[str, dict] = {}

    def criar(self) -> str:
        conversa_id = str(uuid.uuid4())
        self.dados[conversa_id] = {"mensagens": [], "ultimo_documento": None}
        return conversa_id

    def ler(self, conversa_id):
        memoria = self.dados.get(conversa_id)
        return {**memoria, "mensagens": list(memoria["mensagens"])} if memoria else None

    def gravar(self, conversa_id, memoria):
        self.dados[conversa_id] = memoria


class MiauRicio:
    def __init__(self, encontrou=True, fontes=True, encontra_na=1) -> None:
        self.perguntas: list[str] = []
        self.encontrou = encontrou
        self.fontes = fontes
        self.encontra_na = encontra_na

    def responder(self, pergunta):
        self.perguntas.append(pergunta)
        if len(self.perguntas) < self.encontra_na:
            return {"texto": "Não encontrei.", "encontrou": False, "fontes": []}
        return {
            "texto": "Faça um bolo de banana [1].\n\nUse a banana bem madura.",
            "encontrou": self.encontrou,
            "fontes": [{"numero": 1, "titulo": "Aproveitamento"}]
            if self.fontes
            else [],
        }


class Verificador:
    def __init__(self, aprovado=True) -> None:
        self.alegacoes: list[str] = []
        self.aprovado = aprovado

    def verificar(self, alegacao):
        self.alegacoes.append(alegacao)
        return {
            "veredito": {
                "classificacao": "parcial",
                "mensagem": "A base cobre só parte da alegação.",
                "fontes": [],
                "aprovado_pela_validacao": self.aprovado,
            },
            "retornos": 0,
            "historico": [],
        }


class Recibaldo:
    """Fila e estado do documento: a leitura termina depois de `consultas_ate_ler`."""

    def __init__(
        self, status_final="concluido", consultas_ate_ler=2, alimentos=None, itens=None
    ) -> None:
        self.encaminhados: list[tuple] = []
        self.consultas = 0
        self.status_final = status_final
        self.consultas_ate_ler = consultas_ate_ler
        self.alimentos = alimentos or []
        self.itens = itens or []

    def encaminhar(self, anexo, pergunta, identificador):
        self.encaminhados.append((anexo, pergunta, identificador))
        return "doc-1"

    def consultar(self, documento_id):
        self.consultas += 1
        if self.consultas < self.consultas_ate_ler:
            return {"documento_id": documento_id, "status": "processando"}
        return {
            "documento_id": documento_id,
            "status": self.status_final,
            "resposta": "Li uma nota fiscal de mercado, com 6 itens.",
            "alimentos": self.alimentos,
            "nota": {"itens": self.itens},
        }

    def perguntas_de_receita(self, documento_id, texto):
        if not self.alimentos:
            return []
        return [
            f"Que receita posso fazer com {' e '.join(self.alimentos)}?",
            f"Que receita posso fazer com {self.alimentos[0]}?",
        ]
