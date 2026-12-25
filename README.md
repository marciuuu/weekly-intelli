# Weekly Intel Digest (v1.1)

[![Weekly Intel Digest](https://github.com/marciuuu/weekly-intelli/actions/workflows/weekly_digest.yml/badge.svg)](https://github.com/marciuuu/weekly-intelli/actions/workflows/weekly_digest.yml)

Pipeline modular em Python que coleta notícias e alertas dos últimos **7 dias** via RSS em **4 categorias**, gera uma curadoria concisa em **PT-BR** com **Gemini** (`gemini-3.5-flash-lite` + Structured Output via Pydantic) e entrega por e-mail (**HTML + PDF paginado**) em **Bcc**. Roda **de graça** no **GitHub Actions** todo domingo às **08h00 (Brasília)**.

```mermaid
flowchart LR
  A[config/sources.yaml] --> B[collector: RSS + fallback Google News]
  B --> C[summarizer: Gemini + Pydantic]
  C --> D[templates/digest.html]
  D --> E[PDF paginado - WeasyPrint]
  D --> F[Gmail SMTP: HTML + PDF, Bcc]
  C -.-> G[(Publishers: Notion futuro)]
```

## Novidades da v1.1

- **4 categorias ativas (25 fontes validadas):** Cibersegurança, Inteligência Artificial, Mercado de TI & Engenharia de Software e AgroTech & Indústria.
- **Teto rígido de 3 a 4 destaques por categoria** (~14 a 16 itens no total) para evitar fadiga de leitura.
- **Badges contextuais por categoria:** severidade (`Crítica`, `Alta`, `Média`) para Cibersegurança; `Lançamento`, `Arquitetura`, `Pesquisa`, `Ferramenta` para IA e TI; `Macro`, `Mercado`, `Regulação`, `Tendência` para AgroTech.
- **Bloco fixo de aprofundamento ("1 tema da semana para aprofundar — Inglês ou Lab")** + **Mini-glossário da semana (1 a 2 termos)**.
- **Tempo estimado de leitura** no cabeçalho (`~X min de leitura`), **link clicável explícito** (`Ler fonte original →`) no rodapé de cada card, **quebra de página corrigida no PDF** e **linha discreta de saúde dos feeds** no rodapé.
- **Keepalive mensal** (`.github/workflows/keepalive.yml`) para impedir a pausa automática de 60 dias do GitHub Actions sem sujar o histórico de commits.

## Preview

> Para exibir as capturas abaixo no repositório, salve os prints em `docs/assets/` com os nomes `email-preview.png` e `pdf-preview.png`.

| E-mail no Gmail | PDF paginado (WeasyPrint) |
| :---: | :---: |
| ![Preview do E-mail no Gmail](docs/assets/email-preview.png) | ![Preview do PDF gerado](docs/assets/pdf-preview.png) |

## Estrutura

| Caminho | Função |
|---|---|
| `config/sources.yaml` | 4 categorias e 25 fontes (feeds validados) |
| `src/collector.py` | Coleta paralela, filtro de 7 dias, dedupe, fallback Google News e saúde dos feeds |
| `src/summarizer.py` | Schema Pydantic, badges contextuais, tempo de leitura e chamada ao Gemini |
| `src/pdf_exporter.py` | Render Jinja2 → HTML e PDF paginado (WeasyPrint) |
| `src/mailer.py` | Gmail SMTP com destinatários em Bcc |
| `src/main.py` | Orquestração + ponto de extensão `PUBLISHERS` |
| `templates/digest.html` | Layout responsivo para e-mail e impressão/PDF |
| `.github/workflows/weekly_digest.yml` | Agendamento semanal (`0 11 * * 0` UTC = domingo 08h BRT) |
| `.github/workflows/keepalive.yml` | Reabilitação mensal via API do GitHub (anti-pausa de 60 dias) |

## Categorias e Fontes Validadas

Todas as 25 fontes foram testadas via HTTP/Python (25/12/2026). Fontes sem RSS nativo ou com feed descontinuado usam automaticamente **Google News RSS** (`when:7d`), com fallback automático para todas as demais em caso de 403/404/timeout:

| Categoria | Fontes |
|---|---|
| **Cibersegurança (Blue Team, SecOps & Threat Intel)** | The Hacker News, BleepingComputer, Krebs on Security, CISO Advisor, CERT.br, CISA Advisories, SANS ISC, Microsoft Security Blog, Unit 42, Dragos *(Google News)* |
| **Inteligência Artificial (IA & Pesquisa Aplicada)** | arXiv `cs.AI`, MIT Technology Review AI, OpenAI News, Google AI Blog, Hugging Face Blog, Anthropic News *(Google News)* |
| **Mercado de TI & Engenharia de Software** | Hacker News Frontpage, InfoQ, TabNews, TLDR Tech |
| **AgroTech & Indústria** | AgFunderNews, Future Farming, Canal Rural, Embrapa *(Google News PT-BR)*, NovaCana |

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

## Estendendo para o Notion

`src/main.py` expõe `PUBLISHERS`: lista de funções que recebem o objeto `Digest` (Pydantic; `digest.model_dump()` gera o JSON). Implemente `publish_to_notion(digest)`, adicione `NOTION_TOKEN`/`NOTION_DATABASE_ID` aos secrets e registre a função na lista. Falhas de publishers não impedem o envio do e-mail.

## Segurança e privacidade

- Segredos apenas via variáveis de ambiente/GitHub Secrets (`.env` está no `.gitignore`).
- Destinatários em `Bcc`; o conteúdo dos feeds é tratado como não confiável (prompt anti-injection e URLs validadas contra a coleta).

## Testes

```bash
pip install pytest && pytest
```
