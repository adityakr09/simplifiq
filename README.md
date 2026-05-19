# SimplifIQ — AI-Powered Lead Automation System

> **Assessment Submission** — End-to-end prototype that automates the full prospect journey: form intake → company enrichment → personalised PDF report → email delivery.

---

## System Architecture

```
[Lead Form] ──POST──▶ FastAPI /submit-lead
                           │
                    Background Task
                           │
              ┌────────────┼─────────────────┐
              │            │                 │
         [Enrichment]  [PDF Gen]        [Email Send]
              │            │                 │
         Scrape URL +  ReportLab        aiosmtplib
         Claude API    Platypus         (HTML + PDF)
                           │
                    [BONUS: Sheets]   [BONUS: Drive]
                    Append lead row   Archive PDF copy
```

### Technology Choices

| Layer | Choice | Rationale |
|---|---|---|
| Backend | **FastAPI** | Async-native, auto OpenAPI docs, lightweight |
| AI Enrichment | **Claude claude-sonnet-4-20250514** | Best-in-class reasoning for business analysis |
| Web Scraping | **httpx + BeautifulSoup4** | Async-compatible, handles redirects gracefully |
| PDF Generation | **ReportLab Platypus** | Full design control, no external deps |
| Email | **aiosmtplib** | Async SMTP, works with Gmail & any provider |
| Sheets/Drive | **Google APIs v4** | Direct REST calls (no heavy SDK) |

---

## Quick Start

### 1. Clone & install

```bash
git clone <repo>
cd simplifiq
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your API keys
```

Minimum required to run the full pipeline:
```
ANTHROPIC_API_KEY=sk-ant-...   # For AI enrichment
SMTP_HOST=smtp.gmail.com       # For email delivery
SMTP_USER=you@gmail.com
SMTP_PASS=your-app-password    # Gmail: use App Password
EMAIL_FROM_ADDR=you@gmail.com
```

### 3. Run the server

```bash
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000** in your browser.

---

## Project Structure

```
simplifiq/
├── main.py                 # FastAPI app + pipeline orchestrator
├── models.py               # Pydantic data models (LeadSubmission, LeadStatus)
├── requirements.txt
├── .env.example
│
├── utils/
│   ├── enrichment.py       # Website scraping + Claude AI insights
│   ├── pdf_generator.py    # Multi-page branded PDF report
│   ├── email_sender.py     # HTML email + PDF attachment
│   ├── sheets_logger.py    # [BONUS] Google Sheets row append
│   └── drive_archiver.py   # [BONUS] Google Drive PDF upload
│
├── templates/
│   └── index.html          # Lead intake form (animated, responsive)
│
├── static/                 # Static assets
└── reports/                # Generated PDFs (auto-created)
```

---

## Feature Walkthrough

### 1 — Lead Intake & Validation
- Clean multi-field form with real-time client-side validation
- FastAPI + Pydantic validates all fields server-side (email format, URL normalisation)
- Returns a `lead_id` immediately; processing happens in a background task
- Frontend polls `/status/{lead_id}` every 2s and shows a live pipeline progress UI

### 2 — Company Data Enrichment (`utils/enrichment.py`)
**Strategy (with graceful fallbacks):**
1. Async HTTP scrape of the company website (10s timeout)
2. Extracts: page title, meta description, OG tags, H1/H2 headings, nav items, body text
3. Feeds all signals to Claude (claude-sonnet-4-20250514) with a structured JSON prompt
4. Claude returns: summary, strengths, challenges, opportunities, next steps, audit scores, personalised message
5. If website scrape fails → enrichment continues with company name + industry only
6. If Claude API fails → deterministic fallback content ensures pipeline never breaks

### 3 — PDF Report Generation (`utils/pdf_generator.py`)
Professional 4-page A4 report using ReportLab Platypus:
- **Cover page**: Dark branded cover with company name, overall score, and metadata
- **Page 2 — Executive Summary**: Personalised callout, company overview, two-column snapshot, strengths vs challenges grid
- **Page 3 — Opportunity Areas**: Numbered opportunity cards with descriptions
- **Page 4 — Next Steps + Scorecard**: Step-by-step recommendations, visual score bars per dimension, CTA block
- Every page has header/footer with branding and page numbers

### 4 — Email Delivery (`utils/email_sender.py`)
- Async SMTP with STARTTLS (compatible with Gmail, SendGrid SMTP, Mailgun, etc.)
- Branded HTML email with prospect's opportunities highlighted
- PDF attached as `SimplifIQ_Report_<Company>.pdf`
- Plain-text fallback for accessibility

### 5 — [BONUS] Google Sheets Logging (`utils/sheets_logger.py`)
- Authenticates via Service Account JWT (no SDK dependency)
- Auto-creates header row on first run
- Appends: Lead ID, timestamp, contact details, company, report status, email sent flag
- Live leads tracker — every submission visible in real time

### 6 — [BONUS] Google Drive Archive (`utils/drive_archiver.py`)
- Uploads PDF to a specified Drive folder
- Sets `reader` permission for `anyone` (shareable link)
- Returns the `webViewLink` stored in lead status

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Lead intake form |
| `POST` | `/submit-lead` | Submit lead, returns `lead_id` |
| `GET` | `/status/{lead_id}` | Poll pipeline status |
| `GET` | `/report/{lead_id}` | Download PDF report |

**POST `/submit-lead` payload:**
```json
{
  "first_name": "Priya",
  "last_name": "Sharma",
  "email": "priya@techvista.io",
  "company_name": "TechVista Solutions",
  "website": "https://techvista.io",
  "industry": "SaaS / Software",
  "company_size": "51–200 employees",
  "role": "CEO",
  "pain_points": "Scaling sales pipeline"
}
```

**GET `/status/{lead_id}` response:**
```json
{
  "lead_id": "lead_20250519_priya",
  "status": "complete",
  "email_sent": true,
  "sheets_logged": true,
  "drive_url": "https://drive.google.com/...",
  "report_path": "reports/lead_20250519_priya.pdf"
}
```

---

## Google Sheets Setup (BONUS)

1. Create a Google Service Account in GCP Console with **Sheets API** enabled
2. Download the JSON key file
3. Share your target spreadsheet with the service account email
4. Set `GOOGLE_SERVICE_ACCOUNT_JSON=/path/to/key.json` and `GOOGLE_SHEETS_ID=<sheet_id>` in `.env`

## Google Drive Setup (BONUS)

1. Enable **Drive API** on the same service account
2. Share the target Drive folder with the service account email (Editor)
3. Set `GOOGLE_DRIVE_FOLDER_ID=<folder_id>` in `.env`

---

## Error Handling & Resilience

| Scenario | Handling |
|---|---|
| Website unreachable / blocks scrapers | Scrape fails silently; AI enriches from name + industry |
| Claude API timeout or error | Deterministic fallback insights used; pipeline continues |
| SMTP failure | Email marked as unsent; lead status updated; PDF still available for download |
| Sheets/Drive failure | Logged as warning; does not fail the pipeline |
| Invalid form data | Pydantic validation returns 422 with field-level errors |

---

## Assumptions & Tradeoffs

- **In-memory lead store**: Uses a Python dict for this prototype. In production, replace with PostgreSQL/Redis for persistence and horizontal scaling.
- **Synchronous PDF generation**: Runs in a thread pool executor to avoid blocking the event loop; acceptable for low-to-medium volume.
- **No rate limiting**: For production, add per-IP rate limiting on `/submit-lead` to prevent abuse.
- **Service Account auth**: Chosen over OAuth2 for the bonus features as it's server-side and doesn't require user interaction. In a multi-tenant product, per-user OAuth would be appropriate.
- **ReportLab over WeasyPrint/Puppeteer**: Fully deterministic, no headless browser needed, smaller dependency footprint.

---

## Local Development (No API Keys)

The system degrades gracefully without credentials:
- Without `ANTHROPIC_API_KEY`: Uses deterministic fallback insights (still generates a valid report)
- Without SMTP config: Email is logged to console; PDF downloadable via `/report/{lead_id}`
- Without Google credentials: Sheets/Drive steps skip silently

This means the full pipeline **runs and produces a PDF** with zero external dependencies in offline/dev mode.
