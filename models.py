"""
Data models for SimplifIQ lead automation.
"""

from typing import Optional
from pydantic import BaseModel, EmailStr, field_validator


class LeadSubmission(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    company_name: str
    website: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None
    role: Optional[str] = None
    pain_points: Optional[str] = None
    message: Optional[str] = None

    @field_validator("website", mode="before")
    @classmethod
    def normalise_url(cls, v):
        if not v:
            return v
        v = v.strip()
        if v and not v.startswith(("http://", "https://")):
            v = "https://" + v
        return v

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class LeadStatus(BaseModel):
    lead_id: str
    email: str
    company: str
    status: str  # queued | enriching | generating_report | sending_email | complete | failed
    submitted_at: str
    completed_at: Optional[str] = None
    enrichment_summary: Optional[str] = None
    report_path: Optional[str] = None
    email_sent: bool = False
    sheets_logged: bool = False
    drive_url: Optional[str] = None
    error: Optional[str] = None
