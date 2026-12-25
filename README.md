# Weekly Intel Digest

Pipeline em Python que coleta notícias e alertas de segurança via RSS dos últimos 7 dias, gera uma curadoria em **PT-BR** com **Gemini** (Structured Output via Pydantic) e entrega por e-mail (HTML + PDF anexo). Roda **de graça** no **GitHub Actions** todo domingo às **08h00 (Brasília)**.

```mermaid
flowchart LR
  A[config/sources.yaml] --> B[collector: RSS + fallback Google News]
  B --> C[summarizer: Gemini + Pydantic]
  C --> D[templates/digest.html]
  D --> E[PDF paginado - WeasyPrint]
  D --> F[Gmail SMTP: HTML + PDF, Bcc]
  C -.-> G[(Publishers: Notion futuro)]
```

## Estrutura

| Caminho | Função |
|---|---|
| `config/sources.yaml` | Categorias e fontes (feeds validados) |
| `src/collector.py` | Coleta, filtro de 7 dias, dedupe, fallback Google News |
| `src/summarizer.py` | Modelos Pydantic + chamada ao Gemini |
| `src/pdf_exporter.py` | Render Jinja2 → HTML e PDF (WeasyPrint) |
| `src/mailer.py` | Gmail SMTP, destinatários em Bcc |
| `src/main.py` | Orquestração + ponto de extensão `PUBLISHERS` |
| `.github/workflows/weekly_digest.yml` | Agendamento (cron `0 11 * * 0` UTC = 08h BRT) |

## Fontes e descoberta de feeds

Todas as 10 fontes foram testadas (HTTP 200 + entradas válidas) em 25/12/2026:

| Fonte | Feed usado | Observação |
|---|---|---|
| The Hacker News | `feeds.feedburner.com/TheHackersNews` | nativo |
| BleepingComputer | `bleepingcomputer.com/feed/` | home dá 403 para bots; `/feed/` responde 200 |
| Krebs on Security | `krebsonsecurity.com/feed/` | nativo |
| CISO Advisor | `cisoadvisor.com.br/feed/` | nativo |
| CERT.br | `cert.br/rss` | nativo (publica pouco) |
| CISA Advisories | `cisa.gov/cybersecurity-advisories/all.xml` | a URL da página não tem `/feed`; este é o feed oficial |
| SANS ISC | `isc.sans.edu/rssfeed.xml` | nativo |
| Microsoft Security Blog | `microsoft.com/en-us/security/blog/feed/` | nativo |
| Unit 42 | `unit42.paloaltonetworks.com/feed/` | feed geral do blog |
| Dragos | Google News RSS `site:dragos.com when:7d` | `blog.rss` existe, mas só expõe 3 itens desatualizados → `force_fallback: true` |

**Fallback automático:** se um feed nativo falhar (403/404/timeout/sem entradas), o coletor usa
`https://news.google.com/rss/search?q=site:<dominio>+when:7d` e registra um `WARNING` no log. Feeds com erro nunca interrompem a execução.

Para adicionar categorias (TI/Engenharia, AgroTech, arXiv, GRC), veja os exemplos comentados em `config/sources.yaml`.

## Uso local

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # preencha as variáveis

python -m src.main --no-llm --no-email   # testa coleta + layout/PDF sem chave
python -m src.main --dry-run             # com Gemini, sem e-mail
python -m src.main                       # execução completa
```

Saídas em `output/` (`.html`, `.pdf`, `.json`). **WeasyPrint** precisa de Pango: no Ubuntu `sudo apt install libpango-1.0-0 libpangoft2-1.0-0`; no Windows siga o [guia oficial](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#windows) (GTK/MSYS2) ou use Docker/WSL.

## Configuração no GitHub

1. Faça fork/push do repositório.
2. Em **Settings → Secrets and variables → Actions**, crie os *secrets*:
   - `GEMINI_API_KEY` — [Google AI Studio](https://aistudio.google.com/apikey)
   - `GMAIL_USER` — conta Gmail remetente
   - `GMAIL_APP_PASSWORD` — [senha de app](https://myaccount.google.com/apppasswords) (exige verificação em 2 etapas)
   - `EMAIL_RECIPIENTS` — e-mails separados por vírgula (enviados em **Bcc**)
   - (opcional) variável `GEMINI_MODEL` (padrão `gemini-3.5-flash-lite`)
3. Rode manualmente em **Actions → Weekly Intel Digest → Run workflow** (há opção *dry run*).

> O cron do GitHub pode atrasar alguns minutos e workflows agendados são pausados após 60 dias sem atividade no repositório.

## Estendendo para o Notion

`src/main.py` expõe `PUBLISHERS`: lista de funções que recebem o objeto `Digest` (Pydantic; `digest.model_dump()` gera o JSON). Implemente `publish_to_notion(digest)`, adicione `NOTION_TOKEN`/`NOTION_DATABASE_ID` aos secrets e registre a função na lista. Falhas de publishers não impedem o envio do e-mail.

## Segurança e privacidade

- Segredos apenas via variáveis de ambiente/GitHub Secrets (`.env` está no `.gitignore`).
- Destinatários em `Bcc`; o conteúdo dos feeds é tratado como não confiável (prompt anti-injection e URLs validadas contra a coleta).

## Testes

```bash
pip install pytest && pytest
```
