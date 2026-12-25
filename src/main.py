"""Orquestrador: coleta -> Gemini -> HTML/PDF -> e-mail -> (extensões)."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv

from . import collector, mailer, pdf_exporter, summarizer
from .summarizer import Digest

log = logging.getLogger("weekly_intel_digest")
BRT = timezone(timedelta(hours=-3))
ROOT = Path(__file__).resolve().parent.parent

# --------------------------------------------------------------------------- #
# Pontos de extensão
# --------------------------------------------------------------------------- #
# Cada publisher recebe o objeto Digest (Pydantic) já validado. Para integrar o
# Notion no futuro, implemente `publish_to_notion` e registre-o em PUBLISHERS.
# Falhas em publishers são logadas e NÃO impedem o envio do e-mail.


def publish_to_notion(digest: Digest) -> None:
    """Placeholder para a integração futura com a API do Notion.

    Receba `digest` (digest.model_dump() / digest.model_dump_json() dão o JSON) e
    crie uma página/linhas de database via `notion-client`, lendo NOTION_TOKEN e
    NOTION_DATABASE_ID do ambiente.
    """
    raise NotImplementedError("Integração com Notion ainda não implementada")


PUBLISHERS: list[Callable[[Digest], None]] = [
    # publish_to_notion,  # descomente quando implementado
]


def run_publishers(digest: Digest) -> None:
    for publisher in PUBLISHERS:
        try:
            publisher(digest)
            log.info("Publisher %s concluído", publisher.__name__)
        except Exception:  # noqa: BLE001
            log.exception("Publisher %s falhou (ignorado)", publisher.__name__)


# --------------------------------------------------------------------------- #


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Weekly Intel Digest")
    p.add_argument("--config", default=str(collector.DEFAULT_CONFIG), help="caminho do sources.yaml")
    p.add_argument("--output-dir", default=str(ROOT / "output"), help="pasta de saída (HTML, PDF, JSON)")
    p.add_argument("--no-llm", action="store_true", help="não chama o Gemini (digest offline, para teste de layout)")
    p.add_argument("--no-pdf", action="store_true", help="não gera PDF")
    p.add_argument("--no-email", action="store_true", help="não envia e-mail")
    p.add_argument("--dry-run", action="store_true", help="atalho para --no-email")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    for noisy in ("fontTools", "weasyprint"):
        logging.getLogger(noisy).setLevel(logging.ERROR)

    now = datetime.now(timezone.utc)
    settings, _ = collector.load_config(args.config)
    start = (now - timedelta(days=settings.lookback_days)).astimezone(BRT)
    end = now.astimezone(BRT)
    period_start, period_end = f"{start:%d/%m/%Y}", f"{end:%d/%m/%Y}"
    generated_at = f"{end:%d/%m/%Y %H:%M} (BRT)"
    stamp = f"{end:%Y-%m-%d}"

    # 1. Coleta
    result = collector.collect(args.config, now=now)
    if not result.items:
        log.error("Nenhum item coletado nos últimos %d dias; abortando.", settings.lookback_days)
        return 1
    feed_health = result.health_summary()

    # 2. Curadoria
    if args.no_llm:
        digest = summarizer.build_offline_digest(
            result.items, period_start, period_end, generated_at, feed_health=feed_health
        )
    else:
        digest = summarizer.summarize(
            result.items, period_start, period_end, generated_at, feed_health=feed_health
        )

    # 3. HTML + PDF
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"digest-{stamp}.json").write_text(digest.model_dump_json(indent=2), encoding="utf-8")
    html = pdf_exporter.render_html(digest)
    html_path = out / f"digest-{stamp}.html"
    html_path.write_text(html, encoding="utf-8")
    pdf_path: Path | None = None
    if not args.no_pdf:
        pdf_path = pdf_exporter.export_pdf(html, out / f"weekly-intel-digest-{stamp}.pdf")

    # 4. Extensões (Notion etc.)
    run_publishers(digest)

    # 5. E-mail
    if args.no_email or args.dry_run:
        log.info("E-mail não enviado (dry-run). Saídas em %s", out)
        return 0
    sender = os.environ.get("GMAIL_USER")
    password = os.environ.get("GMAIL_APP_PASSWORD")
    recipients = mailer.parse_recipients(os.environ.get("EMAIL_RECIPIENTS"))
    if not sender or not password:
        log.error("GMAIL_USER e GMAIL_APP_PASSWORD são obrigatórios para enviar e-mail")
        return 1
    mailer.send_email(
        sender, password, recipients or [sender],
        subject=f"Weekly Intel Digest — {period_start} a {period_end}",
        html=html, pdf_path=pdf_path,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
