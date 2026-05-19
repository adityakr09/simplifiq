"""
Email delivery module.

Sends the personalised PDF report to the prospect via SMTP (or Gmail API).
Supports:
  - aiosmtplib (SMTP with TLS/STARTTLS)
  - Falls back to logging if SMTP is not configured (for local dev)

Environment variables:
  SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS
  EMAIL_FROM_NAME   (default: "SimplifIQ Team")
  EMAIL_FROM_ADDR   (required)
"""

import logging
import mimetypes
import os
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import aiosmtplib

from models import LeadSubmission

logger = logging.getLogger("simplifiq.email")

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
EMAIL_FROM_NAME = os.getenv("EMAIL_FROM_NAME", "SimplifIQ Team")
EMAIL_FROM_ADDR = os.getenv("EMAIL_FROM_ADDR", SMTP_USER)


async def send_report_email(lead: LeadSubmission, report_path: str, enriched: dict) -> bool:
    """
    Sends a branded HTML email with the PDF report attached.
    Returns True on success, False on failure (never raises).
    """
    if not SMTP_HOST or not SMTP_USER:
        logger.warning("SMTP not configured — skipping email send (logged locally)")
        _log_email_locally(lead, report_path)
        return False

    try:
        msg = _build_message(lead, report_path, enriched)
        async with aiosmtplib.SMTP(hostname=SMTP_HOST, port=SMTP_PORT, use_tls=False) as smtp:
            await smtp.starttls()
            await smtp.login(SMTP_USER, SMTP_PASS)
            await smtp.send_message(msg)
        logger.info(f"Email sent to {lead.email}")
        return True
    except Exception as e:
        logger.error(f"Email send failed: {e}")
        return False


def _build_message(lead: LeadSubmission, report_path: str, enriched: dict) -> MIMEMultipart:
    msg = MIMEMultipart("mixed")
    msg["Subject"] = f"Your SimplifIQ Business Intelligence Report — {lead.company_name}"
    msg["From"] = f"{EMAIL_FROM_NAME} <{EMAIL_FROM_ADDR}>"
    msg["To"] = lead.email

    html_body = _render_email_html(lead, enriched)
    alt = MIMEMultipart("alternative")
    alt.attach(MIMEText(_render_email_plain(lead, enriched), "plain"))
    alt.attach(MIMEText(html_body, "html"))
    msg.attach(alt)

    # Attach PDF
    pdf_bytes = Path(report_path).read_bytes()
    attachment = MIMEApplication(pdf_bytes, _subtype="pdf")
    attachment.add_header(
        "Content-Disposition",
        "attachment",
        filename=f"SimplifIQ_Report_{lead.company_name.replace(' ', '_')}.pdf",
    )
    msg.attach(attachment)
    return msg


def _render_email_html(lead: LeadSubmission, enriched: dict) -> str:
    opp_items = "".join(
        f"<li style='margin-bottom:8px'><strong>{o.get('title','')}</strong> — {o.get('description','')[:120]}...</li>"
        for o in enriched.get("opportunity_areas", [])
    )
    tags = " ".join(
        f"<span style='background:#EFF6FF;color:#3B82F6;padding:2px 8px;border-radius:12px;font-size:12px'>{t}</span>"
        for t in enriched.get("tags", [])
    )
    return f"""
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"></head>
<body style="margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#F8FAFC">
  <table width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;margin:0 auto">
    <!-- Header -->
    <tr>
      <td style="background:#0F172A;padding:28px 32px">
        <div style="color:#3B82F6;font-size:11px;letter-spacing:2px;text-transform:uppercase;margin-bottom:8px">Business Intelligence Report</div>
        <div style="color:white;font-size:22px;font-weight:700">{lead.company_name}</div>
      </td>
    </tr>
    <!-- Blue stripe -->
    <tr><td style="background:#3B82F6;height:3px"></td></tr>
    <!-- Body -->
    <tr>
      <td style="background:white;padding:32px">
        <p style="color:#1E293B;font-size:15px;line-height:1.6;margin-top:0">
          Hi <strong>{lead.first_name}</strong>,
        </p>
        <p style="color:#334155;font-size:14px;line-height:1.7">
          {enriched.get("personalized_message", f"Thank you for reaching out. We've prepared a personalised Business Intelligence Report for {lead.company_name}.")}
        </p>
        <p style="color:#334155;font-size:14px;line-height:1.7">
          Your full report is attached to this email as a PDF. Here's a quick snapshot of the key opportunities we've identified:
        </p>
        <!-- Opportunities -->
        <div style="background:#F8FAFC;border-left:3px solid #3B82F6;padding:16px 20px;margin:20px 0;border-radius:0 8px 8px 0">
          <p style="color:#0F172A;font-weight:600;margin:0 0 12px">Key Opportunities for {lead.company_name}</p>
          <ul style="color:#334155;font-size:13px;line-height:1.6;padding-left:20px;margin:0">
            {opp_items}
          </ul>
        </div>
        <!-- Tags -->
        <p style="margin-bottom:8px;color:#64748B;font-size:12px">Tagged as:</p>
        <div style="margin-bottom:24px">{tags}</div>
        <!-- CTA -->
        <table cellpadding="0" cellspacing="0">
          <tr>
            <td style="background:#3B82F6;border-radius:6px;padding:12px 24px">
              <span style="color:white;font-size:14px;font-weight:600;text-decoration:none">
                📎 PDF Report Attached
              </span>
            </td>
          </tr>
        </table>
        <p style="color:#64748B;font-size:13px;margin-top:24px;line-height:1.6">
          If you have any questions or would like to book a discovery call to discuss these insights in depth, simply reply to this email — we're looking forward to connecting.
        </p>
        <p style="color:#334155;font-size:14px">
          Warm regards,<br>
          <strong>The SimplifIQ Team</strong>
        </p>
      </td>
    </tr>
    <!-- Footer -->
    <tr>
      <td style="background:#F1F5F9;padding:16px 32px;text-align:center">
        <p style="color:#94A3B8;font-size:11px;margin:0">
          This report was generated specifically for {lead.company_name} and is confidential.<br>
          © {__import__('datetime').datetime.utcnow().year} SimplifIQ
        </p>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def _render_email_plain(lead: LeadSubmission, enriched: dict) -> str:
    opps = "\n".join(f"  • {o.get('title')}: {o.get('description','')[:100]}" for o in enriched.get("opportunity_areas", []))
    return f"""Hi {lead.first_name},

{enriched.get("personalized_message", f"Thank you for your interest. Please find your personalised report for {lead.company_name} attached.")}

KEY OPPORTUNITIES
{opps}

Your full Business Intelligence Report is attached as a PDF.

Reply to this email to book a discovery call.

The SimplifIQ Team
"""


def _log_email_locally(lead: LeadSubmission, report_path: str):
    logger.info(
        f"[LOCAL MODE] Would send email:\n"
        f"  To: {lead.email}\n"
        f"  Subject: SimplifIQ Report — {lead.company_name}\n"
        f"  PDF: {report_path}"
    )
