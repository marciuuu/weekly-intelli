# Weekly Intel Digest

Coleta semanal automatizada via RSS, curadoria estruturada em português com Gemini e envio por e-mail (HTML + PDF) rodando de graça no GitHub Actions.

[![Weekly Intel Digest](https://github.com/marciuuu/weekly-intelli/actions/workflows/weekly_digest.yml/badge.svg)](https://github.com/marciuuu/weekly-intelli/actions/workflows/weekly_digest.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Gemini 3.5 Flash Lite](https://img.shields.io/badge/Gemini-3.5--flash--lite-4285F4?logo=google&logoColor=white)
![100% Free Tier](https://img.shields.io/badge/Custo-100%25%20Free%20Tier-15803D)

## Por que este projeto existe

Acompanhar toda semana o que realmente importa em **Cibersegurança (Blue Team/SecOps)**, **Inteligência Artificial**, **Mercado de TI/Engenharia** e **AgroTech** costuma exigir tempo que não existe na rotina — ou termina em dezenas de abas abertas e newsletters repetitivas. O Weekly Intel Digest automatiza esse filtro: todo domingo às 08h00 (horário de Brasília), ele lê 25 fontes públicas, descarta ruído e entrega um único relatório em HTML e PDF com menos de 10 minutos de leitura.

## Preview (Resultado Real)

| Visualização no Gmail (HTML) | Relatório paginado (PDF via WeasyPrint) |
| :---: | :---: |
| ![Preview do e-mail no Gmail](docs/assets/email-preview.png) | ![Preview do PDF gerado](docs/assets/pdf-preview.png) |

## Como funciona (Arquitetura)

```text
GitHub Actions (cron: domingo 08h00 BRT / 11h00 UTC)
       │
       ▼
config/sources.yaml ──► src/collector.py ──► src/summarizer.py
  (4 categorias,         (RSS/Atom 7d +       (Gemini 3.5 Flash Lite
   25 fontes)             fallback GNews)      + Pydantic schema)
                                                    │
                    ┌───────────────────────────────┴──────────────────┐
                    ▼                                                  ▼
          templates/digest.html                                 PUBLISHERS (hook)
                    │                                            (Notion futuro)
         ┌──────────┴──────────┐
         ▼                     ▼
  HTML no corpo       src/pdf_exporter.py
         │            (PDF paginado A4)
         └──────────┬──────────┘
                    ▼
             src/mailer.py ──► Gmail SMTP (múltiplos destinatários em Bcc)
                    │
                    └──► GitHub Actions Artifacts (HTML, PDF e JSON por 30 dias)
```

Principais recursos implementados:

- **4 categorias configuráveis via YAML:** 25 fontes validadas em Cibersegurança (10), Inteligência Artificial (6), Mercado de TI & Engenharia de Software (4) e AgroTech & Indústria (5), com fallback automático via Google News RSS (`when:7d`) caso algum feed falhe e linha discreta de saúde da coleta no rodapé.
- **Curadoria estruturada com Gemini (`gemini-3.5-flash-lite` + Pydantic):** limite rígido de 3 a 4 destaques por categoria (~14 a 16 itens no total) para evitar fadiga de leitura, badges contextuais por assunto, links originais preservados e validados contra a coleta, tempo estimado de leitura no cabeçalho, mini-glossário (1 a 2 termos) e 1 tema da semana para aprofundar em inglês ou em lab.
- **Entrega dupla:** e-mail responsivo em HTML + PDF paginado em A4 (WeasyPrint) sem corte de cards entre páginas, salvo também nos Artifacts do workflow por 30 dias e enviado via Gmail SMTP com destinatários em `Bcc`.
- **Operação sem custo e sem manutenção:** agendamento semanal no GitHub Actions (`cron: "0 11 * * 0"`) combinado ao workflow mensal `keepalive.yml`, que reabilita o agendamento via GitHub API para evitar a pausa automática de 60 dias sem criar commits artificiais.

## Estrutura do Projeto

```text
weekly-intel-digest/
├── .github/
│   └── workflows/
│       ├── weekly_digest.yml    # Execução semanal (domingo 08h BRT) e manual
│       └── keepalive.yml        # Reabilitação mensal via API (anti-pausa 60 dias)
├── config/
│   └── sources.yaml             # Categorias, fontes RSS e regras de fallback
├── docs/
│   └── assets/
│       ├── email-preview.png    # Captura do e-mail renderizado no Gmail
│       └── pdf-preview.png      # Captura do PDF gerado pelo WeasyPrint
├── src/
│   ├── __init__.py
│   ├── collector.py             # Coleta paralela, janela de 7 dias, fallback e saúde
│   ├── summarizer.py            # Schema Pydantic, badges, leitura e chamada ao Gemini
│   ├── pdf_exporter.py          # Renderização Jinja2 e exportação para PDF
│   ├── mailer.py                # Envio via Gmail SMTP com destinatários em Bcc
│   └── main.py                  # Orquestração CLI e ponto de extensão PUBLISHERS
├── templates/
│   └── digest.html              # Template HTML responsivo e estilizado para impressão
├── tests/
│   └── test_pipeline.py         # Testes unitários do pipeline (pytest)
├── .env.example                 # Modelo de variáveis de ambiente para uso local
├── .gitignore
├── pytest.ini
├── requirements.txt
└── README.md
```

## Como usar no seu próprio GitHub (Passo a Passo)

1. **Faça um fork ou clone do repositório** para a sua conta no GitHub.
2. **Gere as credenciais gratuitas:**
   - Crie uma chave da API do Gemini no [Google AI Studio](https://aistudio.google.com/apikey).
   - Na conta Gmail que enviará o digest, ative a verificação em duas etapas e gere uma **Senha de App** em [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. **Cadastre os secrets do repositório** em **Settings → Secrets and variables → Actions → Repository secrets**:

| Secret | Obrigatório | Descrição |
| :--- | :---: | :--- |
| `GEMINI_API_KEY` | Sim | Chave gerada no Google AI Studio |
| `GMAIL_USER` | Sim | Endereço Gmail remetente (ex.: `voce@gmail.com`) |
| `GMAIL_APP_PASSWORD` | Sim | Senha de App de 16 caracteres do Gmail |
| `EMAIL_RECIPIENTS` | Sim | Destinatários em `Bcc`, separados por vírgula |

   *(Opcional)* Para trocar o modelo padrão (`gemini-3.5-flash-lite`), crie uma variável de repositório chamada `GEMINI_MODEL` na aba **Variables**.

4. **Execute o primeiro teste manual:** acesse **Actions → Weekly Intel Digest → Run workflow**. Você pode marcar `dry_run` para gerar apenas o HTML/PDF nos Artifacts antes de disparar o primeiro e-mail.

## Personalização e Execução Local

### Ajustando fontes e categorias

Toda a configuração de entrada fica em `config/sources.yaml`. Para adicionar, desativar ou remover fontes/categorias, basta editar o arquivo — nenhuma mudança de código é necessária:

```yaml
- name: "Minha Nova Categoria"
  enabled: true
  sources:
    - name: "Nome do Portal"
      url: "https://exemplo.com/feed/"
      fallback_domain: "exemplo.com"
```

### Rodando localmente

```bash
python -m venv .venv
source .venv/bin/activate      # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env           # preencha suas credenciais locais
```

Comandos úteis:

```bash
# Testes unitários
pip install pytest && pytest

# Pipeline completo sem enviar e-mail (gera HTML, PDF e JSON em output/)
python -m src.main --dry-run

# Teste rápido de coleta e layout sem consumir a API do Gemini e sem enviar e-mail
python -m src.main --no-llm --no-email

# Pular geração de PDF (útil no Windows sem GTK/Pango instalados)
python -m src.main --dry-run --no-pdf
```

> **Nota para Windows:** o WeasyPrint depende das bibliotecas nativas GTK/Pango para exportar PDF. No runner Linux do GitHub Actions (`ubuntu-latest`) isso já é instalado automaticamente pelo workflow; localmente no Windows, você pode usar `--no-pdf`, rodar via WSL/Docker (`python:3.12-slim`) ou instalar o runtime GTK seguindo a documentação do WeasyPrint.

## Roadmap

- **Arquivamento automático no Notion:** implementar `publish_to_notion(digest)` utilizando o hook `PUBLISHERS` já preparado em `src/main.py` (falhas de publishers são isoladas e não impedem o envio do e-mail).
- **Histórico de deduplicação entre edições:** evitar repetir na semana seguinte notícias que continuaram em destaque em feeds de baixa frequência.
- **Resumo de métricas de custo/tokens:** registrar nos logs do workflow o total de tokens consumidos por edição para acompanhar o uso dentro do Free Tier.
- **Suporte a outros canais de entrega:** opção de envio do resumo executivo via Telegram ou webhook do Discord usando o mesmo contrato `PUBLISHERS`.
