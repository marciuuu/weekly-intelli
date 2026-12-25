"""Envio por Gmail SMTP: HTML no corpo + PDF anexo, destinatários em Bcc."""

from __future__ import annotations

import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

log = logging.getLogger(__name__)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465


def parse_recipients(raw: str | None) -> list[str]:
    """Aceita lista separada por vírgula, ponto-e-vírgula ou quebra de linha."""
    if not raw:
        return []
    seen: dict[str, None] = {}
    for part in re.split(r"[,;\s]+", raw):
        part = part.strip()
        if part:
            seen.setdefault(part.lower(), None)
    return list(seen)


def build_message(
    sender: str,
    recipients: list[str],
    subject: str,
    html: str,
    pdf_path: Path | None,
    plain_text: str = "Seu cliente de e-mail não exibe HTML. Veja o PDF em anexo.",
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = sender  # destinatário visível = o próprio remetente; os demais vão em Bcc
    msg["Bcc"] = ", ".join(recipients)
    msg["Subject"] = subject
    msg.set_content(plain_text)
    msg.add_alternative(html, subtype="html")
    if pdf_path:
        msg.add_attachment(
            Path(pdf_path).read_bytes(), maintype="application", subtype="pdf", filename=Path(pdf_path).name
        )
    return msg


def send_email(
    sender: str,
    app_password: str,
    recipients: list[str],
    subject: str,
    html: str,
    pdf_path: Path | None = None,
) -> None:
    if not recipients:
        raise ValueError("Nenhum destinatário configurado (EMAIL_RECIPIENTS)")
    msg = build_message(sender, recipients, subject, html, pdf_path)
    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context, timeout=60) as smtp:
        smtp.login(sender, app_password)
        # send_message remove o cabeçalho Bcc da mensagem e entrega aos destinatários Bcc.
        smtp.send_message(msg, from_addr=sender, to_addrs=[sender, *recipients])
    log.info("E-mail enviado para %d destinatário(s) em Bcc", len(recipients))
