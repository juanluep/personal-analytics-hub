"""Envío SMTP con estados honestos (T21, docs/dashboard.md).

- Desactivado por defecto (``REPORTS_ENABLED=false``) hasta prueba aprobada.
- Una intención de envío por periodo: reintentos no duplican.
- Estados: sent (con mensaje aceptado), uncertain (error tras aceptar el
  mensaje: puede haber llegado), failed (no se aceptó).
"""

from __future__ import annotations

import asyncio
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid


@dataclass(slots=True)
class SendResult:
    status: str  # sent | uncertain | failed
    message_id: str | None
    error: str | None


class SmtpUncertainError(Exception):
    """El servidor aceptó el mensaje pero luego falló: estado incierto."""


def build_message(
    *,
    sender: str,
    recipient: str,
    subject: str,
    html: str,
    plain_text: str,
) -> EmailMessage:
    """MIME multiparte: HTML con alternativa de texto plano accesible."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain="pah.local")
    message.set_content(plain_text)
    message.add_alternative(html, subtype="html")
    return message


def _send_sync(
    message: EmailMessage,
    *,
    host: str,
    port: int,
    user: str,
    password: str,
    starttls: bool,
) -> str:
    with smtplib.SMTP(host, port, timeout=20) as server:
        server.ehlo()
        if starttls:
            server.starttls()
            server.ehlo()
        if user and password:
            server.login(user, password)
        message_id = server.send_message(message)
        if not message_id:
            # send_message devuelve el Message-ID si el servidor confirma;
            # sin confirmación clara el estado queda incierto (T21).
            raise SmtpUncertainError("SMTP aceptó el envío sin confirmar el mensaje")
        return str(message_id)


async def send_report_email(
    *,
    host: str,
    port: int,
    user: str,
    password: str,
    starttls: bool,
    sender: str,
    recipient: str,
    subject: str,
    html: str,
    plain_text: str,
) -> SendResult:
    """Envía el informe y clasifica el resultado de forma conservadora."""
    message = build_message(
        sender=sender, recipient=recipient, subject=subject, html=html, plain_text=plain_text
    )
    try:
        message_id = await asyncio.to_thread(
            _send_sync,
            message,
            host=host,
            port=port,
            user=user,
            password=password,
            starttls=starttls,
        )
        return SendResult(status="sent", message_id=message_id, error=None)
    except SmtpUncertainError as exc:
        return SendResult(status="uncertain", message_id=None, error=str(exc))
    except smtplib.SMTPException as exc:
        return SendResult(status="failed", message_id=None, error=f"SMTP: {exc}")
    except OSError as exc:
        return SendResult(status="failed", message_id=None, error=f"red: {type(exc).__name__}")
