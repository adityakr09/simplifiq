"""
Google Drive Archiver (BONUS)
==============================
Uploads the generated PDF to a Google Drive folder.

Required env vars:
  GOOGLE_SERVICE_ACCOUNT_JSON  — same as sheets (reuses auth)
  GOOGLE_DRIVE_FOLDER_ID       — target folder ID in Drive
"""

import json
import logging
import os
from pathlib import Path

import httpx

logger = logging.getLogger("simplifiq.drive")

DRIVE_FOLDER_ID = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")
SA_JSON = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")


async def archive_to_drive(report_path: str, lead) -> str | None:
    """
    Uploads the PDF to Drive. Returns the shareable URL or None on failure.
    """
    if not DRIVE_FOLDER_ID or not SA_JSON:
        logger.info("Google Drive not configured — skipping archive")
        return None

    try:
        from utils.sheets_logger import _get_access_token
        token = await _get_access_token()
        url = await _upload_file(token, report_path, lead)
        logger.info(f"PDF archived to Drive: {url}")
        return url
    except Exception as e:
        logger.warning(f"Drive archive failed: {e}")
        return None


async def _upload_file(token: str, report_path: str, lead) -> str:
    filename = f"SimplifIQ_Report_{lead.company_name.replace(' ', '_')}.pdf"
    pdf_bytes = Path(report_path).read_bytes()

    metadata = json.dumps({
        "name": filename,
        "parents": [DRIVE_FOLDER_ID],
        "mimeType": "application/pdf",
    })

    boundary = "simplifiq_boundary_abc123"
    body = (
        f"--{boundary}\r\n"
        f"Content-Type: application/json; charset=UTF-8\r\n\r\n"
        f"{metadata}\r\n"
        f"--{boundary}\r\n"
        f"Content-Type: application/pdf\r\n\r\n"
    ).encode() + pdf_bytes + f"\r\n--{boundary}--".encode()

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,webViewLink",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            content=body,
        )
        resp.raise_for_status()
        data = resp.json()
        file_id = data.get("id")

        # Make it readable by anyone with link
        await client.post(
            f"https://www.googleapis.com/drive/v3/files/{file_id}/permissions",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"role": "reader", "type": "anyone"},
        )
        return data.get("webViewLink", f"https://drive.google.com/file/d/{file_id}/view")
