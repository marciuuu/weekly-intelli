"""Renderização do template HTML e exportação para PDF (WeasyPrint)."""

from __future__ import annotations

import logging
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .summarizer import Digest, estimate_reading_time

log = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


def render_html(digest: Digest, template_name: str = "digest.html") -> str:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html"]),
    )
    total = sum(len(s.items) for s in digest.sections)
    reading_minutes = digest.reading_time_minutes or estimate_reading_time(digest)
    return env.get_template(template_name).render(
        digest=digest,
        total_items=total,
        reading_minutes=reading_minutes,
    )


def export_pdf(html: str, output_path: Path | str) -> Path:
    # Import tardio: WeasyPrint exige libs nativas (Pango); só falha se o PDF for usado.
    from weasyprint import HTML

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html, base_url=str(TEMPLATES_DIR)).write_pdf(str(output_path))
    log.info("PDF gerado: %s (%d KB)", output_path, output_path.stat().st_size // 1024)
    return output_path
