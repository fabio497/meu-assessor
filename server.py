#!/usr/bin/env python3
"""Servidor do Meu Assessor — Schnorr & Advogados Associados (versão pública hospedável).

- Serve a página pública (public/).
- POST /api/perguntar: recebe a pergunta e as CCTs escolhidas, localiza as
  cláusulas relevantes, chama o Gemini e devolve a resposta preparada.
- A chave do Gemini é lida SOMENTE da variável de ambiente GEMINI_API_KEY.
- Limite de consultas por visitante/dia (proteção de custo e abuso).
- Nenhum dado pessoal é coletado ou gravado.

Sem dependências externas: apenas a biblioteca padrão do Python 3.
"""

import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import date
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import acervo_core

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "20"))
MAX_PERGUNTA = 500

CCTS = acervo_core.carregar_ccts()
CCTS_POR_ID = {c["id"]: c for c in CCTS}

# --- Limite diário por visitante (em memória; zera na virada do dia) -------
_trava = threading.Lock()
_contador = {}  # (ip, data) -> quantidade


def registrar_consulta(ip: str) -> bool:
    """Retorna True se a consulta é permitida; False se estourou o limite."""
    hoje = date.today().isoformat()
    chave = (ip, hoje)
    with _trava:
        # limpeza simples de dias anteriores
        for k in [k for k in _contador if k[1] != hoje]:
            del _contador[k]
        atual = _contador.get(chave, 0)
        if atual >= DAILY_LIMIT:
            return False
        _contador[chave] = atual + 1
        return True


def chamar_gemini(prompt: str) -> str:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY não configurada no servidor.")
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 4096},
    }
    req = urllib.request.Request(
        GEMINI_URL,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        saida = json.loads(resp.read().decode("utf-8"))
    partes = []
    for cand in saida.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            if part.get("text"):
                partes.append(part["text"])
    texto = "".join(partes).strip()
    if not texto:
        raise RuntimeError("Resposta vazia do provedor de IA.")
    return texto


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)

    def log_message(self, fmt, *args):  # log enxuto, sem dados da pergunta
        pass

    def _json(self, codigo: int, obj: dict):
        corpo = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if self.path == "/api/ccts":
            self._json(200, {
                "ccts": [
                    {k: c[k] for k in ("id", "titulo", "registro", "local", "vigencia")}
                    for c in CCTS
                ],
                "limite_diario": DAILY_LIMIT,
            })
            return
        if self.path == "/api/saude":
            self._json(200, {"ok": True})
            return
        super().do_GET()

    def do_POST(self):
        if self.path != "/api/perguntar":
            self._json(404, {"erro": "Rota não encontrada."})
            return

        ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
        if not registrar_consulta(ip):
            self._json(429, {
                "erro": "Você atingiu o limite de consultas de hoje. "
                        "Tente novamente amanhã ou fale com o escritório."
            })
            return

        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            dados = json.loads(self.rfile.read(tamanho).decode("utf-8"))
        except Exception:
            self._json(400, {"erro": "Pedido inválido."})
            return

        pergunta = str(dados.get("pergunta", "")).strip()[:MAX_PERGUNTA]
        ids = dados.get("ccts") or []
        if len(pergunta) < 3:
            self._json(400, {"erro": "Escreva a sua pergunta."})
            return
        escolhidas = [CCTS_POR_ID[i] for i in ids if i in CCTS_POR_ID]
        if not escolhidas:
            self._json(400, {"erro": "Escolha ao menos uma convenção coletiva para consultar."})
            return

        trechos = acervo_core.montar_trechos(pergunta, escolhidas)
        prompt = acervo_core.montar_prompt(pergunta, trechos)
        inicio = time.time()
        try:
            resposta = chamar_gemini(prompt)
        except urllib.error.HTTPError as exc:
            self._json(502, {"erro": f"O serviço de respostas está indisponível no momento (erro {exc.code}). Tente em alguns minutos."})
            return
        except Exception:
            self._json(502, {"erro": "O serviço de respostas está indisponível no momento. Tente em alguns minutos."})
            return

        fontes = [
            {
                "cct": item["cct"]["titulo"],
                "registro": item["cct"]["registro"],
                "clausulas": [cl["titulo"] for cl in item["clausulas"]],
            }
            for item in trechos
        ]
        self._json(200, {
            "resposta": resposta,
            "fontes": fontes,
            "tempo_segundos": round(time.time() - inicio, 1),
        })


def main():
    porta = int(os.environ.get("PORT", "8000"))
    servidor = ThreadingHTTPServer(("0.0.0.0", porta), Handler)
    print(f"Meu Assessor ouvindo na porta {porta} "
          f"({len(CCTS)} CCTs carregadas, limite diário {DAILY_LIMIT}/visitante)")
    servidor.serve_forever()


if __name__ == "__main__":
    main()
