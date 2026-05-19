"""
Google Sheets Logger (BONUS)
==============================
Appends lead data to a Google Sheet using the Sheets API v4.

Auth: Service Account JSON key (GOOGLE_SERVICE_ACCOUNT_JSON env var)
      OR Application Default Credentials

Required env vars:
  GOOGLE_SERVICE_ACCOUNT_JSON  — path to service account key file (or JSON string)
  GOOGLE_SHEETS_ID             — the spreadsheet ID
"""

import json
import logging
import os
from datetime import datetime

import httpx

logger = logging.getLogger("simplifiq.sheets")

SHEETS_ID = os.getenv("GOOGLE_SHEETS_ID", "")
SA_JSON = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")

SHEET_HEADERS = [
    "Lead ID", "Timestamp", "First Name", "Last Name", "Email",
    "Company", "Industry", "Company Size", "Role", "Website",
    "Pain Points", "Report Status", "Email Sent", "Report Path",
]


async def log_to_sheets(lead_id: str, lead, status) -> bool:
    """
    Appends a row to the configured Google Sheet.
    Returns True on success, silently returns False on failure.
    """
    if not SHEETS_ID or not SA_JSON:
        logger.info("Google Sheets not configured — skipping log")
        return False

    try:
        token = await _get_access_token()
        await _ensure_headers(token)
        await _append_row(token, lead_id, lead, status)
        logger.info(f"Logged lead {lead_id} to Google Sheets")
        return True
    except Exception as e:
        logger.warning(f"Sheets logging failed: {e}")
        return False


async def _get_access_token() -> str:
    """Obtain OAuth2 access token from service account credentials."""
    import time
    import base64
    import json as _json

    # Load credentials
    sa_data = SA_JSON.strip()
    if os.path.isfile(sa_data):
        with open(sa_data) as f:
            creds = _json.load(f)
    else:
        creds = _json.loads(sa_data)

    # Build JWT
    now = int(time.time())
    header = base64.urlsafe_b64encode(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()).rstrip(b"=")
    payload = base64.urlsafe_b64encode(json.dumps({
        "iss": creds["client_email"],
        "scope": "https://www.googleapis.com/auth/spreadsheets",
        "aud": "https://oauth2.googleapis.com/token",
        "iat": now,
        "exp": now + 3600,
    }).encode()).rstrip(b"=")

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    private_key = serialization.load_pem_private_key(creds["private_key"].encode(), password=None)
    sig_input = header + b"." + payload
    signature = private_key.sign(sig_input, padding.PKCS1v15(), hashes.SHA256())
    jwt = sig_input + b"." + base64.urlsafe_b64encode(signature).rstrip(b"=")

    async with httpx.AsyncClient() as client:
        resp = await client.post("https://oauth2.googleapis.com/token", data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": jwt.decode(),
        })
        resp.raise_for_status()
        return resp.json()["access_token"]


async def _ensure_headers(token: str):
    """Write header row if the sheet is empty."""
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{SHEETS_ID}/values/Sheet1!A1"
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, headers={"Authorization": f"Bearer {token}"})
        data = resp.json()
        if data.get("values"):
            return  # Headers already exist

        await client.put(
            f"https://sheets.googleapis.com/v4/spreadsheets/{SHEETS_ID}/values/Sheet1!A1?valueInputOption=RAW",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"values": [SHEET_HEADERS]},
        )


async def _append_row(token: str, lead_id: str, lead, status):
    row = [
        lead_id,
        datetime.utcnow().isoformat(),
        lead.first_name,
        lead.last_name,
        lead.email,
        lead.company_name,
        lead.industry or "",
        lead.company_size or "",
        lead.role or "",
        lead.website or "",
        lead.pain_points or "",
        status.status,
        str(status.email_sent),
        status.report_path or "",
    ]
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{SHEETS_ID}/values/Sheet1!A1:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS"
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"values": [row]},
        )
        resp.raise_for_status()
