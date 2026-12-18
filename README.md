# Meu Assessor — Schnorr & Advogados Associados

**Meu Assessor** é o produto público do Schnorr & Advogados Associados em que
o visitante conversa com o **assessor jurídico do escritório**: ele acolhe a
pergunta em linguagem simples, explica a regra geral do tema, diz o que a
Convenção Coletiva escolhida estabelece (com citação literal da cláusula) e
orienta o próximo passo prático.

- **Endereço do produto:** `meuassessor.advschnorr.com.br`
- **Base de documentos:** somente as CCTs arquivadas em `data/` — hoje a de
  Petrolina/PE (PE000489/2026) e a de Juazeiro/BA (BA000418/2026), textos
  integrais. Nada de CLT, livros ou outras fontes como documento.
- **Sem upload público:** novas CCTs entram por atualização dos arquivos em
  `data/` + novo deploy.
- **Proteções:** limite de consultas por visitante/dia, aviso OAB de conteúdo
  informativo na página e no fim de cada resposta, nenhum dado pessoal
  coletado ou gravado.
- **Tecnologia:** Python 3 apenas com a biblioteca padrão (sem dependências).

## Estrutura

| Arquivo | Função |
|---|---|
| `server.py` | Servidor web + endpoint `POST /api/perguntar` |
| `acervo_core.py` | Carga das CCTs, busca de cláusulas e montagem do prompt do assessor |
| `public/index.html` | Página pública do Meu Assessor (fundo escuro, dourado, serifada) |
| `data/ccts.json` | Catálogo das convenções disponíveis |
| `data/*.md` | Textos integrais das CCTs |
| `testar_resposta.py` | Teste real de qualidade (usa o helper do Gemini já conectado) |
| `teste-resposta-gestante.md` | Resultado do teste de referência (gestante × CCT Petrolina) |

## Variáveis de ambiente (obrigatórias/aceitas)

| Variável | Obrigatória | Descrição |
|---|---|---|
| `GEMINI_API_KEY` | **Sim** | Chave da API do Google Gemini (AI Studio). Entra **só** como variável de ambiente — nunca no código. |
| `GEMINI_MODEL` | Não | Modelo do Gemini. Padrão: `gemini-3.5-flash`. |
| `DAILY_LIMIT` | Não | Consultas por visitante/dia. Padrão: `20`. |
| `PORT` | Não | Porta do servidor. A Railway injeta automaticamente. |

## Rodar localmente

```bash
GEMINI_API_KEY=<chave> python3 server.py
# abre em http://localhost:8000
```

## Deploy na Railway (passos)

1. Na Railway, criar um novo projeto e um serviço a partir deste repositório/
   pasta (`meu-assessor-app`). O `railway.json` já define o comando de
   início (`python3 server.py`) e o `runtime.txt` fixa o Python 3.12.
2. No serviço, em **Settings → Variables**, cadastrar:
   - `GEMINI_API_KEY` com a chave do AI Studio;
   - opcionalmente `DAILY_LIMIT` e `GEMINI_MODEL`.
3. Contratar/confirmar o plano Hobby (US$ 5/mês) — **decisão e pagamento são
   do Fábio**, fora deste pacote.
4. Fazer o deploy e abrir a URL gerada pela Railway para conferir a página.
5. Rodar uma pergunta de teste (ex.: "tenho uma gestante, posso demitir?",
   CCT de Petrolina) e confirmar a resposta com a cláusula 28ª citada.

## Apontar o subdomínio meuassessor.advschnorr.com.br (Cloudflare)

1. Na Railway, no serviço: **Settings → Networking → Custom Domain**,
   adicionar `meuassessor.advschnorr.com.br`. A Railway mostra o alvo (CNAME)
   que deve ser criado.
2. Na Cloudflare, no DNS de `advschnorr.com.br`, criar o registro:
   - Tipo: **CNAME**
   - Nome: `meuassessor`
   - Alvo: o endereço informado pela Railway no passo 1
   - Proxy: **DNS only** (nuvem cinza) até o certificado ser emitido; depois,
     pode ligar o proxy se desejado.
3. Aguardar a Railway emitir o certificado (minutos) e testar
   `https://meuassessor.advschnorr.com.br`.

## Atualizar a base (nova CCT)

1. Colocar o texto integral da nova CCT em `data/` (arquivo `.md`).
2. Cadastrar a convenção em `data/ccts.json` (id, arquivo, título, registro,
   local, vigência).
3. Novo deploy — a convenção aparece automaticamente no seletor da página.

## Teste de qualidade

```bash
python3 testar_resposta.py
```

Usa o helper já conectado do Gemini, com o mesmo prompt do servidor, e grava
o resultado em `teste-resposta-gestante.md`.
