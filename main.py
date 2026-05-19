"""
SimplifIQ Lead Automation System
=================================
End-to-end lead intake → enrich → report → email pipeline.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from utils.enrichment import enrich_company
from utils.pdf_generator import generate_report
from utils.email_sender import send_report_email
from utils.sheets_logger import log_to_sheets
from utils.drive_archiver import archive_to_drive
from models import LeadSubmission, LeadStatus

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("simplifiq")

# In-memory store for demo (replace with DB in production)
lead_store: dict[str, LeadStatus] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("SimplifIQ Lead Automation starting up...")
    os.makedirs("reports", exist_ok=True)
    yield
    logger.info("SimplifIQ shutting down.")


app = FastAPI(
    title="SimplifIQ Lead Automation",
    description="Automated lead capture → enrichment → report → email pipeline",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/reports", StaticFiles(directory="reports"), name="reports")
templates = Jinja2Templates(directory="templates")


# ─────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    from pathlib import Path
    html = Path("templates/index.html").read_text(encoding="utf-8")
    return HTMLResponse(content=html)


@app.post("/submit-lead")
async def submit_lead(lead: LeadSubmission, background_tasks: BackgroundTasks):
    """
    Accepts lead form data and kicks off the background automation pipeline.
    Returns immediately with a tracking ID so the UI can poll for status.
    """
    lead_id = f"lead_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{lead.email.split('@')[0]}"
    lead_store[lead_id] = LeadStatus(
        lead_id=lead_id,
        email=lead.email,
        company=lead.company_name,
        status="queued",
        submitted_at=datetime.utcnow().isoformat(),
    )
    background_tasks.add_task(run_pipeline, lead_id, lead)
    logger.info(f"Lead queued: {lead_id} for {lead.company_name}")
    return {"lead_id": lead_id, "status": "queued", "message": "Processing started"}


@app.get("/status/{lead_id}")
async def get_status(lead_id: str):
    if lead_id not in lead_store:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead_store[lead_id]


@app.get("/report/{lead_id}")
async def download_report(lead_id: str):
    status = lead_store.get(lead_id)
    if not status or not status.report_path:
        raise HTTPException(status_code=404, detail="Report not ready")
    return FileResponse(status.report_path, media_type="application/pdf", filename=f"SimplifIQ_Report_{status.company}.pdf")


# ─────────────────────────────────────────────
# Pipeline
# ─────────────────────────────────────────────

async def run_pipeline(lead_id: str, lead: LeadSubmission):
    """
    Full automation pipeline:
    1. Enrich company data
    2. Generate PDF report
    3. Send email with report
    4. [BONUS] Log to Google Sheets
    5. [BONUS] Archive to Google Drive
    """
    status = lead_store[lead_id]

    try:
        # ── Step 1: Enrich ──────────────────────────────────
        status.status = "enriching"
        logger.info(f"[{lead_id}] Enriching company data for: {lead.company_name}")
        enriched = await enrich_company(lead)
        status.enrichment_summary = enriched.get("summary", "")
        logger.info(f"[{lead_id}] Enrichment complete")

        # ── Step 2: Generate PDF ────────────────────────────
        status.status = "generating_report"
        logger.info(f"[{lead_id}] Generating PDF report")
        report_path = await generate_report(lead_id, lead, enriched)
        status.report_path = report_path
        logger.info(f"[{lead_id}] Report saved: {report_path}")

        # ── Step 3: Send Email ──────────────────────────────
        status.status = "sending_email"
        logger.info(f"[{lead_id}] Sending email to {lead.email}")
        email_sent = await send_report_email(lead, report_path, enriched)
        status.email_sent = email_sent
        logger.info(f"[{lead_id}] Email sent: {email_sent}")

        # ── Step 4: Sheets Logging (BONUS) ──────────────────
        sheets_logged = await log_to_sheets(lead_id, lead, status)
        status.sheets_logged = sheets_logged

        # ── Step 5: Drive Archive (BONUS) ───────────────────
        drive_url = await archive_to_drive(report_path, lead)
        status.drive_url = drive_url

        status.status = "complete"
        status.completed_at = datetime.utcnow().isoformat()
        logger.info(f"[{lead_id}] Pipeline complete ✓")

    except Exception as exc:
        status.status = "failed"
        status.error = str(exc)
        logger.error(f"[{lead_id}] Pipeline failed: {exc}", exc_info=True)
