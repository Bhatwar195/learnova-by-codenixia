"""Brevo transactional email client over HTTPS with bounded retries."""

from __future__ import annotations

import logging
import time
from html import escape
from typing import Any

import requests

from backend.config import get_settings

logger = logging.getLogger(__name__)

BREVO_SMTP_URL = "https://api.brevo.com/v3/smtp/email"


def render_branded_email_html(title: str, paragraphs: list[str], footer_note: str = "") -> str:
    body_html = "".join(f"<p style='margin:0 0 12px;color:#1e293b;line-height:1.6;'>{escape(p)}</p>" for p in paragraphs)
    note_html = (
        f"<p style='margin:16px 0 0;font-size:12px;color:#64748b;'>{escape(footer_note)}</p>"
        if footer_note
        else ""
    )
    return f"""
    <!DOCTYPE html>
    <html>
      <body style="margin:0;padding:24px;background:#f4f7fb;font-family:Arial,Helvetica,sans-serif;">
        <div style="max-width:600px;margin:0 auto;background:#ffffff;border:1px solid #dbe4f0;border-radius:8px;overflow:hidden;">
          <div style="background:#0f2b5b;color:#ffffff;padding:20px 24px;">
            <div style="font-size:20px;font-weight:700;letter-spacing:0.3px;">Learnova</div>
            <div style="font-size:11px;letter-spacing:1.2px;color:#bfdbfe;margin-top:2px;">BY CODENIXIA &bull; Learn Smarter. Grow Faster.</div>
          </div>
          <div style="padding:24px;">
            <h2 style="margin:0 0 16px;font-size:18px;color:#0f2b5b;">{escape(title)}</h2>
            {body_html}
            {note_html}
          </div>
          <div style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:14px 24px;font-size:12px;color:#475569;">
            Learnova by Codenixia &mdash; Student Enquiries &amp; Learning Support
          </div>
        </div>
      </body>
    </html>
    """


def send_transactional_email(
    recipient_email: str,
    recipient_name: str,
    subject: str,
    html_content: str,
    max_attempts: int = 2,
) -> tuple[dict[str, Any], int]:
    """Send an email via Brevo HTTPS API with limited retries on transient errors."""
    settings = get_settings()
    if not settings.BREVO_API_KEY or not settings.BREVO_SENDER_EMAIL:
        raise ValueError("Brevo configuration (BREVO_API_KEY / BREVO_SENDER_EMAIL) is missing.")

    headers = {
        "accept": "application/json",
        "api-key": settings.BREVO_API_KEY,
        "content-type": "application/json",
    }
    payload = {
        "sender": {
            "name": settings.SENDER_NAME,
            "email": settings.BREVO_SENDER_EMAIL,
        },
        "to": [{"email": recipient_email, "name": recipient_name or recipient_email}],
        "subject": subject,
        "htmlContent": html_content,
    }

    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.post(BREVO_SMTP_URL, headers=headers, json=payload, timeout=15)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < max_attempts:
                time.sleep(1.0 * attempt)
                continue
            response.raise_for_status()
            return response.json(), attempt
        except requests.RequestException as exc:
            last_error = exc
            logger.warning("Brevo send attempt %d failed for %s: %s", attempt, recipient_email, exc)
            if attempt < max_attempts:
                time.sleep(1.0 * attempt)

    raise RuntimeError(str(last_error or "Brevo email send failed."))
