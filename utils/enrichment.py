"""
Company data enrichment module.

Strategy (with graceful fallbacks):
1. Scrape company website for basic signals (description, meta, social links)
2. Use Claude API to analyse signals + generate insights / audit report content
3. If website scraping fails → use company name + industry for AI-only enrichment
"""

import json
import logging
import os
import re
from typing import Any

import httpx
from bs4 import BeautifulSoup

from models import LeadSubmission

logger = logging.getLogger("simplifiq.enrichment")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"  # Free tier


# ─────────────────────────────────────────────
# Public entrypoint
# ─────────────────────────────────────────────

async def enrich_company(lead: LeadSubmission) -> dict[str, Any]:
    """
    Returns a rich dict with company insights used for report generation.
    Never raises — always returns at least minimal data.
    """
    scraped: dict[str, Any] = {}
    if lead.website:
        scraped = await _scrape_website(lead.website)

    insights = await _generate_insights(lead, scraped)
    return {**scraped, **insights}


# ─────────────────────────────────────────────
# Website scraping
# ─────────────────────────────────────────────

async def _scrape_website(url: str) -> dict[str, Any]:
    """
    Lightweight scrape: title, meta description, headings, footer links.
    Times out quickly to avoid blocking the pipeline.
    """
    data: dict[str, Any] = {"scraped": False}
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            resp = await client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (compatible; SimplifIQ-bot/1.0)"},
            )
            resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")

        # Title
        title_tag = soup.find("title")
        data["page_title"] = title_tag.get_text(strip=True) if title_tag else ""

        # Meta description
        meta_desc = soup.find("meta", attrs={"name": re.compile("description", re.I)})
        data["meta_description"] = meta_desc.get("content", "").strip() if meta_desc else ""

        # OG tags
        og_title = soup.find("meta", property="og:title")
        og_desc = soup.find("meta", property="og:description")
        data["og_title"] = og_title.get("content", "").strip() if og_title else ""
        data["og_description"] = og_desc.get("content", "").strip() if og_desc else ""

        # H1/H2 headings (first 5)
        headings = [h.get_text(strip=True) for h in soup.find_all(["h1", "h2"])[:5]]
        data["headings"] = headings

        # Nav links text (useful for understanding product areas)
        nav = soup.find("nav")
        nav_links = []
        if nav:
            nav_links = [a.get_text(strip=True) for a in nav.find_all("a") if a.get_text(strip=True)][:10]
        data["nav_items"] = nav_links

        # Body text (first 1500 chars)
        body_text = soup.get_text(separator=" ", strip=True)
        body_text = re.sub(r"\s+", " ", body_text)[:1500]
        data["body_snippet"] = body_text

        data["scraped"] = True
        logger.info(f"Scraped {url} successfully")

    except Exception as e:
        logger.warning(f"Website scrape failed for {url}: {e}")
        data["scrape_error"] = str(e)

    return data


# ─────────────────────────────────────────────
# AI-powered insights via Claude API
# ─────────────────────────────────────────────

async def _generate_insights(lead: LeadSubmission, scraped: dict) -> dict[str, Any]:
    """
    Uses Groq (Llama 3.3 70B) to produce structured insights from the available data.
    Returns a JSON dict with report sections.
    """
    if not GROQ_API_KEY:
        logger.warning("No GROQ_API_KEY set — using placeholder insights")
        return _fallback_insights(lead)

    context_parts = [
        f"Company Name: {lead.company_name}",
        f"Industry: {lead.industry or 'Unknown'}",
        f"Company Size: {lead.company_size or 'Unknown'}",
        f"Contact: {lead.full_name}, {lead.role or 'Unknown role'}",
        f"Website: {lead.website or 'Not provided'}",
        f"Stated Pain Points: {lead.pain_points or 'Not provided'}",
        f"Message: {lead.message or 'None'}",
    ]
    if scraped.get("scraped"):
        context_parts += [
            f"Page Title: {scraped.get('page_title', '')}",
            f"Meta Description: {scraped.get('meta_description', '')}",
            f"Key Headings: {', '.join(scraped.get('headings', []))}",
            f"Navigation Items: {', '.join(scraped.get('nav_items', []))}",
            f"Website Snippet: {scraped.get('body_snippet', '')[:800]}",
        ]
    context = "\n".join(context_parts)

    prompt = f"""You are a senior business analyst preparing a personalised audit report for a sales prospect.

Given the following company information, produce a detailed JSON analysis.

COMPANY DATA:
{context}

Return ONLY valid JSON (no markdown, no preamble) with exactly these keys:
{{
  "summary": "2-3 sentence executive summary of the company",
  "what_they_do": "Clear explanation of the company's core product/service and value proposition",
  "target_market": "Who their customers are",
  "business_model": "How they make money (SaaS, professional services, marketplace, etc.)",
  "key_strengths": ["strength1", "strength2", "strength3"],
  "observed_challenges": ["challenge1", "challenge2", "challenge3"],
  "industry_context": "2-3 sentences about their industry landscape and trends",
  "opportunity_areas": [
    {{"title": "Opportunity Title", "description": "Detailed explanation of the opportunity and why it matters"}},
    {{"title": "Opportunity Title 2", "description": "..."}},
    {{"title": "Opportunity Title 3", "description": "..."}}
  ],
  "recommended_next_steps": [
    {{"step": "Action title", "rationale": "Why this is important for them"}},
    {{"step": "Action title 2", "rationale": "..."}},
    {{"step": "Action title 3", "rationale": "..."}}
  ],
  "personalized_message": "A warm, specific 2-3 sentence personalised opening for the prospect that references something specific about their business",
  "audit_score": {{
    "digital_presence": {{"score": 7, "note": "Brief note"}},
    "market_positioning": {{"score": 7, "note": "Brief note"}},
    "growth_potential": {{"score": 8, "note": "Brief note"}},
    "operational_efficiency": {{"score": 6, "note": "Brief note"}}
  }},
  "tags": ["tag1", "tag2", "tag3"]
}}

Be specific and avoid generic advice. Reference actual details about the company where possible.
If website data is unavailable, use the company name and industry to provide thoughtful, relevant insights.
"""

    try:
        headers = {
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=45) as client:
            resp = await client.post(
                GROQ_URL,
                headers=headers,
                json={
                    "model": GROQ_MODEL,
                    "max_tokens": 2000,
                    "temperature": 0.3,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"].strip()

            # Strip any accidental markdown fences
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)
            insights = json.loads(raw)
            logger.info("Groq insights generated successfully")
            return insights

    except json.JSONDecodeError as e:
        logger.error(f"Groq returned invalid JSON: {e}")
        return _fallback_insights(lead)
    except Exception as e:
        logger.error(f"Groq API call failed: {e}")
        return _fallback_insights(lead)


def _fallback_insights(lead: LeadSubmission) -> dict:
    """Minimal fallback when AI is unavailable."""
    return {
        "summary": f"{lead.company_name} is a company in the {lead.industry or 'technology'} sector.",
        "what_they_do": f"{lead.company_name} provides products and services to its target customers.",
        "target_market": "Business professionals and organisations",
        "business_model": "To be determined",
        "key_strengths": ["Market presence", "Customer focus", "Domain expertise"],
        "observed_challenges": ["Scaling operations", "Lead conversion", "Process automation"],
        "industry_context": f"The {lead.industry or 'technology'} sector is rapidly evolving with increasing demand for automation and digital transformation.",
        "opportunity_areas": [
            {"title": "Process Automation", "description": "Streamlining manual workflows to increase efficiency."},
            {"title": "Data-Driven Decisions", "description": "Leveraging analytics for better business outcomes."},
            {"title": "Customer Experience", "description": "Enhancing touchpoints to improve satisfaction and retention."},
        ],
        "recommended_next_steps": [
            {"step": "Discovery Call", "rationale": "Understand specific pain points in depth."},
            {"step": "Process Audit", "rationale": "Identify automation opportunities."},
            {"step": "Pilot Programme", "rationale": "Demonstrate ROI with a low-risk trial."},
        ],
        "personalized_message": f"Hi {lead.first_name}, we've taken a close look at {lead.company_name} and put together some tailored insights we believe are highly relevant to where you are right now.",
        "audit_score": {
            "digital_presence": {"score": 6, "note": "Room for improvement"},
            "market_positioning": {"score": 6, "note": "Solid foundation"},
            "growth_potential": {"score": 7, "note": "Strong indicators"},
            "operational_efficiency": {"score": 5, "note": "Key focus area"},
        },
        "tags": [lead.industry or "Technology", "Growth", "Automation"],
    }
