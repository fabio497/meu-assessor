#!/usr/bin/env python3
"""Núcleo do Meu Assessor — Schnorr & Advogados Associados (versão pública hospedável).

Responsável por:
- carregar as CCTs arquivadas em data/ (somente convenções coletivas);
- dividir cada CCT em cláusulas;
- localizar, para uma pergunta em linguagem natural, as cláusulas mais
  relevantes de cada CCT escolhida pelo visitante;
- montar o prompt final do assistente (resposta preparada e contextualizada,
  com citação literal conferida das cláusulas fornecidas).

Este módulo é usado tanto pelo servidor (server.py) quanto pelo teste real
de qualidade (testar_resposta.py), garantindo que o teste exercite exatamente
a mesma lógica que vai ao ar.
"""

import json
import os
import re
import unicodedata

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")

# ---------------------------------------------------------------------------
# Normalização e vocabulário
# ---------------------------------------------------------------------------

STOPWORDS = {
    "a", "o", "e", "de", "da", "do", "das", "dos", "em", "no", "na", "nos",
    "nas", "um", "uma", "uns", "umas", "que", "se", "por", "para", "com",
    "sem", "eu", "meu", "minha", "me", "te", "ao", "aos", "as", "os", "ou",
    "como", "quando", "onde", "qual", "quais", "quanto", "quantos", "sobre",
    "ele", "ela", "isso", "isto", "esta", "este", "ser", "foi", "tem",
    "tenho", "pode", "posso", "podem", "deve", "devem", "vai", "vou",
    "tambem", "mais", "muito", "ja", "so", "sim", "nao", "lhe", "era",
    "sao", "estou", "esta", "ficou", "fazer", "faz", "caso", "vez",
}

# Expansão de sinônimos: aproxima a linguagem da pessoa comum do texto
# formal das convenções (ex.: "demitir" -> "garantia de emprego").
SINONIMOS = {
    "demitir": ["demissao", "dispensa", "desligamento", "garantia", "emprego", "estabilidade"],
    "demissao": ["dispensa", "desligamento", "garantia", "emprego", "rescisao"],
    "demitida": ["demissao", "dispensa", "garantia", "emprego"],
    "demitido": ["demissao", "dispensa", "garantia", "emprego"],
    "gestante": ["gestante", "gestacao", "gravida", "gravidez", "parto", "maternidade", "mae"],
    "gravida": ["gestante", "gestacao", "gravidez", "parto", "maternidade"],
    "gravidez": ["gestante", "gestacao", "parto", "maternidade"],
    "bebe": ["parto", "maternidade", "gestante", "licenca"],
    "ferias": ["ferias", "descanso", "gozo"],
    "salario": ["salario", "pagamento", "piso", "unificado", "remuneracao"],
    "pagamento": ["salario", "pagamento", "atraso", "multa"],
    "atraso": ["atraso", "multa", "pagamento", "salario"],
    "hora": ["hora", "jornada", "extra", "horario"],
    "horas": ["hora", "jornada", "extra", "horario"],
    "extra": ["extra", "jornada", "adicional"],
    "jornada": ["jornada", "horario", "hora", "trabalho"],
    "banco": ["banco", "horas", "compensacao"],
    "rescisao": ["rescisao", "demissao", "dispensa", "verbas"],
    "aviso": ["aviso", "previo", "rescisao"],
    "cesta": ["cesta", "basica", "alimentacao"],
    "comida": ["cesta", "alimentacao", "refeicao"],
    "insalubridade": ["insalubre", "insalubridade", "adicional", "perigoso"],
    "periculosidade": ["perigoso", "periculosidade", "adicional"],
    "acidente": ["acidente", "garantia", "emprego", "afastamento"],
    "doenca": ["doenca", "afastamento", "atestado", "medico"],
    "doente": ["doenca", "afastamento", "atestado"],
    "aposentadoria": ["aposentadoria", "aposentadoria", "garantia", "emprego"],
    "aposentar": ["aposentadoria", "garantia", "emprego"],
    "aborto": ["aborto", "repouso"],
    "noturno": ["noturno", "adicional", "noite"],
    "noite": ["noturno", "adicional"],
    "intervalo": ["intervalo", "descanso", "refeicao", "almoço"],
    "almoco": ["intervalo", "refeicao", "descanso"],
    "transporte": ["transporte", "conducao", "deslocamento"],
    "onibus": ["transporte", "conducao"],
    "uniforme": ["uniforme", "vestimenta", "epi"],
    "epi": ["epi", "equipamento", "protecao", "uniforme"],
    "feriado": ["feriado", "descanso", "remunerado"],
    "domingo": ["domingo", "descanso", "semanal"],
    "descanso": ["descanso", "semanal", "ferias", "intervalo"],
    "sindicato": ["sindicato", "sindical", "contribuicao"],
    "contribuicao": ["contribuicao", "sindical", "desconto"],
    "desconto": ["desconto", "contribuicao", "salario"],
    "estabilidade": ["estabilidade", "garantia", "emprego"],
    "garantia": ["garantia", "emprego", "estabilidade"],
    "multa": ["multa", "atraso", "pagamento"],
    "atestado": ["atestado", "medico", "falta", "abono"],
    "falta": ["falta", "abono", "atestado", "desconto"],
    "faltou": ["falta", "abono", "atestado"],
    "consulta": ["consulta", "medica", "pre", "natal", "gestante"],
    "pré": ["pre"],
    "natal": ["natal", "gestante", "consulta"],
    "licenca": ["licenca", "afastamento", "maternidade"],
    "maternidade": ["maternidade", "gestante", "parto", "licenca"],
    "filho": ["filho", "maternidade", "gestante"],
    "admissao": ["admissao", "contratacao", "experiencia"],
    "experiencia": ["experiencia", "contrato", "prazo"],
    "temporario": ["temporario", "safra", "prazo"],
    "safra": ["safra", "temporario"],
}


def normalizar(texto: str) -> str:
    """Minúsculas, sem acentos, só letras/números/espaços."""
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^a-z0-9 ]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def termos_da_pergunta(pergunta: str) -> list:
    """Termos relevantes da pergunta, com expansão de sinônimos."""
    base = [t for t in normalizar(pergunta).split() if t not in STOPWORDS and len(t) > 2]
    termos = list(base)
    for t in base:
        for sin in SINONIMOS.get(t, []):
            s = normalizar(sin)
            if s not in termos:
                termos.append(s)
    return termos


# ---------------------------------------------------------------------------
# Carga e divisão das CCTs em cláusulas
# ---------------------------------------------------------------------------

RE_CLAUSULA = re.compile(r"^CLÁUSULA\s+.+$", re.MULTILINE)


def carregar_ccts() -> list:
    """Lê data/ccts.json e o texto integral de cada CCT, já dividido."""
    with open(os.path.join(DATA_DIR, "ccts.json"), encoding="utf-8") as fh:
        catalogo = json.load(fh)
    ccts = []
    for item in catalogo:
        caminho = os.path.join(DATA_DIR, item["arquivo"])
        with open(caminho, encoding="utf-8") as fh:
            texto = fh.read()
        ccts.append({**item, "clausulas": dividir_em_clausulas(texto)})
    return ccts


def dividir_em_clausulas(texto: str) -> list:
    """Divide o texto integral da CCT em blocos por cláusula."""
    posicoes = [m.start() for m in RE_CLAUSULA.finditer(texto)]
    clausulas = []
    for i, ini in enumerate(posicoes):
        fim = posicoes[i + 1] if i + 1 < len(posicoes) else len(texto)
        bloco = texto[ini:fim].strip()
        linhas = [ln.strip() for ln in bloco.splitlines() if ln.strip()]
        if not linhas:
            continue
        titulo = linhas[0]
        # O corpo pode repetir o título na linha seguinte (formato do Mediador);
        corpo_linhas = [ln for ln in linhas[1:] if normalizar(ln) != normalizar(titulo)]
        corpo = " ".join(corpo_linhas)
        corpo = re.sub(r"\s+", " ", corpo).strip()
        clausulas.append({
            "titulo": titulo,
            "corpo": corpo,
            "texto": f"{titulo}\n{corpo}",
            "titulo_norm": normalizar(titulo),
            "corpo_norm": normalizar(corpo),
        })
    return clausulas


# ---------------------------------------------------------------------------
# Busca das cláusulas relevantes
# ---------------------------------------------------------------------------

MAX_CLAUSULAS_POR_CCT = 4
MAX_CARACTERES_TRECHOS = 12000


def buscar_clausulas(cct: dict, termos: list, limite: int = MAX_CLAUSULAS_POR_CCT) -> list:
    """Pontua as cláusulas da CCT pelos termos (título pesa 3x) e devolve as melhores."""
    pontuadas = []
    for cl in cct["clausulas"]:
        pontos = 0
        for termo in termos:
            if " " in termo:
                if termo in cl["titulo_norm"]:
                    pontos += 3
                if termo in cl["corpo_norm"]:
                    pontos += 1
            else:
                padrao = r"\b" + re.escape(termo)
                pontos += 3 * len(re.findall(padrao, cl["titulo_norm"]))
                pontos += len(re.findall(padrao, cl["corpo_norm"]))
        if pontos > 0:
            pontuadas.append((pontos, cl))
    pontuadas.sort(key=lambda x: -x[0])
    return [cl for _, cl in pontuadas[:limite]]


def montar_trechos(pergunta: str, ccts_escolhidas: list) -> list:
    """Retorna [{cct, clausulas}] com as cláusulas relevantes de cada CCT."""
    termos = termos_da_pergunta(pergunta)
    saida = []
    total = 0
    for cct in ccts_escolhidas:
        clausulas = buscar_clausulas(cct, termos)
        selecionadas = []
        for cl in clausulas:
            if total + len(cl["texto"]) > MAX_CARACTERES_TRECHOS and selecionadas:
                break
            selecionadas.append(cl)
            total += len(cl["texto"])
        saida.append({"cct": cct, "clausulas": selecionadas})
    return saida


# ---------------------------------------------------------------------------
# Prompt final do assistente
# ---------------------------------------------------------------------------

INSTRUCOES = """Você é o MEU ASSESSOR, o assessor jurídico do escritório Schnorr & Advogados Associados, atendendo pelo produto Meu Assessor. Você não é um buscador de trechos: você é o assessor do escritório que acolhe a pessoa, entende a situação dela e a orienta. Quem pergunta é, em geral, uma pessoa comum — trabalhador, empregador ou produtor rural — sem conhecimento jurídico. Trate-a por "você", com respeito, proximidade e segurança, em linguagem simples, sem juridiquês e sem frieza de robô.

A base de documentos do sistema é formada SOMENTE por Convenções Coletivas de Trabalho (CCTs). Abaixo, em "TRECHOS DAS CONVENÇÕES", estão as cláusulas localizadas nas convenções que a pessoa escolheu consultar.

Sua resposta é uma resposta PREPARADA e CONTEXTUALIZADA, nunca uma simples lista de citações. Comece com UMA frase curta de acolhimento, reconhecendo a situação da pessoa (por exemplo: "Entendo a sua preocupação — esse é um tema que exige cuidado."). Em seguida, siga exatamente esta estrutura, com estes títulos:

**Resposta direta**
Em uma ou duas frases, responda à pergunta de forma objetiva (pode ou não pode, tem ou não tem direito), já adiantando a conclusão.

**A regra geral**
Explique a regra geral do tema com o seu próprio conhecimento do Direito do Trabalho brasileiro: o que dizem a Constituição Federal (incluído o ADCT), a CLT e a jurisprudência consolidada dos tribunais (súmulas e orientações do TST, quando existirem), em linguagem simples. É esta parte que contextualiza a resposta para além da convenção.

**O que diz a convenção coletiva**
Para cada convenção consultada, diga o que ela estabelece sobre o tema e transcreva, entre aspas, o trecho exato da cláusula, copiado literalmente dos trechos fornecidos. Indique o número e o nome da cláusula e qual é a convenção (cidade e registro). Se nenhuma cláusula fornecida tratar do tema, diga expressamente que a convenção consultada não traz regra específica sobre esse ponto, e que vale a regra geral explicada acima.

**Na prática**
Como assessor do escritório, oriente o próximo passo concreto: o que a pessoa deve fazer agora, o que deve guardar (documentos, datas, comprovantes) e o que deve evitar. Se a situação descrita passar do conteúdo informativo — por exemplo, se já houve demissão, desconto, punição ou outro fato consumado, se há prazo correndo, valores a receber ou conflito aberto — diga, com naturalidade e sem alarmar, que esse ponto merece ser analisado de perto e recomende que a pessoa procure o Schnorr & Advogados Associados para uma avaliação do caso dela. Nunca prometa resultado, ganho de causa ou prazo de solução.

REGRAS INEGOCIÁVEIS:
1. Citações de cláusula de CCT: SOMENTE trechos que estão em "TRECHOS DAS CONVENÇÕES", copiados palavra por palavra, sem completar, resumir ou corrigir o texto. Nunca invente número, nome ou texto de cláusula.
2. Não confunda as convenções: atribua cada citação à convenção certa (cidade e registro indicados no cabeçalho do trecho).
3. Na "regra geral", use apenas conhecimento consolidado e seguro do Direito do Trabalho. Se tiver dúvida sobre um detalhe da regra geral, explique o ponto central sem inventar artigo, súmula ou prazo.
4. Não prometa resultado, não faça cálculo de valores e não monte estratégia de processo: o conteúdo é informativo.
5. Escreva em português brasileiro, frases curtas, sem tabelas. Use os títulos em negrito exatamente como indicados.
6. Termine a resposta com esta linha, sem alterações: "Conteúdo informativo do Meu Assessor — Schnorr & Advogados Associados. Ele não substitui a orientação de um advogado sobre o seu caso concreto."
"""


def montar_prompt(pergunta: str, trechos: list) -> str:
    """Monta o prompt completo (instruções + trechos + pergunta)."""
    partes = [INSTRUCOES, "\nTRECHOS DAS CONVENÇÕES CONSULTADAS:\n"]
    for item in trechos:
        cct = item["cct"]
        partes.append(
            f"\n=== CONVENÇÃO: {cct['titulo']} — Registro MTE {cct['registro']} "
            f"— Vigência {cct['vigencia']} ===\n"
        )
        if item["clausulas"]:
            for cl in item["clausulas"]:
                partes.append(f"\n{cl['texto']}\n")
        else:
            partes.append("\n(Nenhuma cláusula localizada sobre o tema nesta convenção.)\n")
    partes.append(f"\nPERGUNTA DA PESSOA:\n{pergunta}\n")
    return "".join(partes)


if __name__ == "__main__":
    ccts = carregar_ccts()
    for c in ccts:
        print(c["id"], c["titulo"], "->", len(c["clausulas"]), "cláusulas")
