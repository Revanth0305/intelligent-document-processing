import json
import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

PROMPT_TEMPLATE = """Extract structured invoice or purchase order JSON from the OCR text below.
Return ONLY valid JSON with these exact keys (null if missing):
doc_type ("INVOICE" or "PURCHASE_ORDER"), invoice_number, invoice_date, due_date,
vendor_name, vendor_gstin, buyer_name, buyer_gstin, place_of_supply, po_reference,
payment_terms, currency, subtotal, cgst, sgst, igst, discount, round_off, grand_total,
line_items (array of {description, hsn_sac, quantity, unit_price, tax_percent, line_amount}).

OCR TEXT:
"""


def try_ai_structured_extraction(raw_text: str) -> tuple[dict[str, Any] | None, str | None]:
    """
    Optional zero-cost-default AI extraction hook.
    Activated only when AI_FALLBACK_PROVIDER ('gemini' or 'openai') AND the matching API key are set.
    Returns (parsed_dict_or_none, log_message_or_none).
    """
    if not settings.ai_enabled or not raw_text.strip():
        return None, None

    provider = settings.ai_fallback_provider.strip().lower()
    prompt = PROMPT_TEMPLATE + raw_text[:6000]

    try:
        if provider == "gemini":
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-1.5-flash:generateContent?key={settings.gemini_api_key.strip()}"
            )
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
            }
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                body = resp.json()
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text), "AI fallback (Gemini) enriched structured extraction."

        if provider == "openai":
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {settings.openai_api_key.strip()}"}
            payload = {
                "model": "gpt-4o-mini",
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": "You extract structured GST invoice JSON."},
                    {"role": "user", "content": prompt},
                ],
            }
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                body = resp.json()
            text = body["choices"][0]["message"]["content"]
            return json.loads(text), "AI fallback (OpenAI) enriched structured extraction."
    except Exception as exc:
        logger.warning("AI fallback failed (%s): %s", provider, exc)
        return None, f"AI fallback ({provider}) skipped due to error: {exc}"

    return None, None
