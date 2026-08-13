"""
app/scheduler/email.py — SMTP email sender for daily digest.

Uses aiosmtplib for async SMTP to avoid blocking the event loop.
Templates produce clean HTML emails with course cards.
"""
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import aiosmtplib

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def _build_html(user_name: str, narrative: str, products: list[dict]) -> str:
    """Build an HTML email body for the daily digest."""
    # Build course cards
    cards_html = ""
    for p in products:
        tags = ", ".join(p.get("tags", [])[:3])
        cards_html += f"""
        <div style="background:#1e1e2e;border:1px solid #313145;border-radius:12px;
                    padding:20px;margin-bottom:16px;">
          <div style="display:flex;justify-content:space-between;align-items:start;">
            <div style="flex:1;">
              <h3 style="color:#c9d1d9;margin:0 0 8px 0;font-size:16px;">{p.get('title','')}</h3>
              <p style="color:#8b949e;margin:0 0 12px 0;font-size:13px;">
                {p.get('category','')} &nbsp;·&nbsp; {p.get('level','')} &nbsp;·&nbsp; 
                {p.get('duration_hours',0):.0f}h
              </p>
              <p style="color:#6e7681;margin:0 0 12px 0;font-size:12px;">{tags}</p>
            </div>
            <div style="text-align:right;min-width:80px;">
              <div style="color:#ffd700;font-size:13px;">★ {p.get('rating',0):.1f}</div>
              <div style="color:#58a6ff;font-weight:bold;font-size:16px;">${p.get('price',0):.2f}</div>
            </div>
          </div>
          <a href="{settings.frontend_url}/products/{p.get('id','')}"
             style="display:inline-block;background:linear-gradient(135deg,#6366f1,#8b5cf6);
                    color:white;padding:8px 20px;border-radius:8px;text-decoration:none;
                    font-size:13px;font-weight:600;">View Course →</a>
        </div>"""

    # Format narrative with line breaks
    narrative_html = narrative.replace("\n\n", "</p><p style='color:#c9d1d9;line-height:1.7;margin-bottom:16px;'>")
    narrative_html = f"<p style='color:#c9d1d9;line-height:1.7;margin-bottom:16px;'>{narrative_html}</p>"

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#0d1117;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
  <div style="max-width:600px;margin:40px auto;padding:0 20px;">
    <!-- Header -->
    <div style="background:linear-gradient(135deg,#6366f1,#8b5cf6);border-radius:16px;
                padding:32px;text-align:center;margin-bottom:24px;">
      <h1 style="color:white;margin:0;font-size:24px;font-weight:700;">
        🎯 Your Daily Learning Digest
      </h1>
      <p style="color:rgba(255,255,255,0.8);margin:8px 0 0 0;font-size:14px;">
        Personalized for {user_name}
      </p>
    </div>

    <!-- Narrative -->
    <div style="background:#161b22;border:1px solid #21262d;border-radius:12px;
                padding:24px;margin-bottom:24px;">
      <h2 style="color:#6366f1;margin:0 0 16px 0;font-size:14px;text-transform:uppercase;
                 letter-spacing:1px;">Your Learning Path</h2>
      {narrative_html}
    </div>

    <!-- Course Cards -->
    <div>
      <h2 style="color:#8b949e;margin:0 0 16px 0;font-size:14px;text-transform:uppercase;
                 letter-spacing:1px;">Recommended Courses</h2>
      {cards_html}
    </div>

    <!-- CTA -->
    <div style="text-align:center;margin-top:32px;">
      <a href="{settings.frontend_url}/recommendations"
         style="display:inline-block;background:linear-gradient(135deg,#6366f1,#8b5cf6);
                color:white;padding:14px 32px;border-radius:12px;text-decoration:none;
                font-size:15px;font-weight:600;">
        View Full Recommendations →
      </a>
    </div>

    <!-- Footer -->
    <div style="text-align:center;margin-top:32px;padding-top:24px;
                border-top:1px solid #21262d;">
      <p style="color:#6e7681;font-size:12px;margin:0;">
        SmartReco · AI-Powered Learning Recommendations<br>
        <a href="{settings.frontend_url}/auth/logout" 
           style="color:#6e7681;">Unsubscribe</a>
      </p>
    </div>
  </div>
</body>
</html>"""


async def send_digest_email(
    to_email: str,
    user_name: str,
    narrative: str,
    products: list[dict],
) -> bool:
    """
    Send a daily digest email asynchronously via SMTP.
    Returns True on success, False on failure.
    """
    if not settings.smtp_user or not settings.smtp_password:
        logger.warning("SMTP not configured — skipping email to %s", to_email)
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "🎯 Your Daily Learning Recommendations — SmartReco"
        msg["From"] = settings.smtp_from
        msg["To"] = to_email

        # Plain text fallback
        plain = f"Your daily learning recommendations from SmartReco:\n\n{narrative}\n\nView at: {settings.frontend_url}/recommendations"
        msg.attach(MIMEText(plain, "plain"))

        # HTML version
        html = _build_html(user_name, narrative, products)
        msg.attach(MIMEText(html, "html"))

        await aiosmtplib.send(
            msg,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user,
            password=settings.smtp_password,
            start_tls=True,
        )
        logger.info("Digest email sent to %s", to_email)
        return True

    except Exception as exc:
        logger.error("Failed to send email to %s: %s", to_email, exc)
        return False
