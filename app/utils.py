from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from typing import Any, Dict

import pdfplumber
from fastapi import UploadFile
from groq import Groq

from app.confif import GROQ_API_KEY, GROQ_DEFAULT_MODEL

ALLOWED_PDF_MIME_TYPES = {"application/pdf"}
FUZZY_LABELS = {
    "client_name": ["client name", "customer name", "bill to", "invoice to", "name"],
    "total_gst": ["total gst", "gst total", "gst amount", "tax total", "tax"],
    "gstin": ["gstin", "gst no", "gst number", "tax id"],
    "items": ["items", "item", "description", "qty", "quantity", "amount", "price"],
}


def _strip_code_fences(raw_text: str) -> str:
    cleaned_text = raw_text.strip()
    if cleaned_text.startswith("```"):
        cleaned_text = re.sub(
            r"^```(?:json)?\s*", "", cleaned_text, flags=re.IGNORECASE
        )
        cleaned_text = re.sub(r"\s*```$", "", cleaned_text)
    return cleaned_text.strip()


def _safe_json_loads(raw_text: str) -> Dict[str, Any]:
    cleaned_text = _strip_code_fences(raw_text)
    return json.loads(cleaned_text)


def _parse_json_response(raw_text: str) -> Dict[str, Any]:
    cleaned_text = _strip_code_fences(raw_text)
    try:
        return json.loads(cleaned_text)
    except json.JSONDecodeError:
        start_index = cleaned_text.find("{")
        end_index = cleaned_text.rfind("}")
        if start_index != -1 and end_index != -1 and end_index > start_index:
            return json.loads(cleaned_text[start_index : end_index + 1])
        raise


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


def _similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, _normalize_text(left), _normalize_text(right)).ratio()


def _best_matching_line(lines: list[str], labels: list[str]) -> str:
    best_line = ""
    best_score = 0.0
    for line in lines:
        for label in labels:
            score = _similarity(line, label)
            if label in _normalize_text(line):
                score += 0.35
            if score > best_score:
                best_score = score
                best_line = line
    return best_line


def _extract_number(text: str) -> float | None:
    match = re.search(
        r"(?<!\w)(?:₹|rs\.?|inr|usd|eur|gbp|\$|€|£)?\s*([0-9][0-9,]*\.?[0-9]*)",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def _extract_gst_value(text: str) -> float | None:
    match = re.search(
        r"(?:gst|tax)[^0-9]{0,20}([0-9][0-9,]*\.?[0-9]*)", text, flags=re.IGNORECASE
    )
    if match:
        try:
            return float(match.group(1).replace(",", ""))
        except ValueError:
            return None
    return _extract_number(text)


def _extract_client_name(lines: list[str]) -> str | None:
    for label in FUZZY_LABELS["client_name"]:
        for line in lines:
            if label in _normalize_text(line):
                cleaned_line = re.sub(
                    rf"(?i).*{re.escape(label)}\s*[:\-]*\s*", "", line
                ).strip()
                if cleaned_line:
                    return cleaned_line
    for line in lines:
        if len(line.split()) <= 6 and not re.search(r"\d", line):
            return line.strip()
    return None


def _extract_items(lines: list[str]) -> list[Dict[str, Any]]:
    items: list[Dict[str, Any]] = []
    for line in lines:
        normalized = _normalize_text(line)
        if not re.search(r"\d", line):
            continue
        if not any(
            keyword in normalized
            for keyword in [
                "item",
                "qty",
                "quantity",
                "price",
                "amount",
                "gst",
                "total",
            ]
        ):
            continue
        quantity_match = re.search(
            r"(?:qty|quantity)\s*[:=]?\s*([0-9]+(?:\.[0-9]+)?)",
            line,
            flags=re.IGNORECASE,
        )
        quantity = float(quantity_match.group(1)) if quantity_match else 1.0
        gst_value = _extract_gst_value(line)
        amount_value = _extract_number(line)
        description = re.sub(
            r"\b(?:qty|quantity|gst|tax|amount|price|total)\b.*$",
            "",
            line,
            flags=re.IGNORECASE,
        ).strip(" :-\t")
        if not description:
            description = line.strip()
        items.append(
            {
                "name": description,
                "price": amount_value,
                "quantity": quantity,
                "gst": gst_value,
            }
        )
    return items


def _extract_total_gst(lines: list[str]) -> float | None:
    gst_values: list[float] = []
    for line in lines:
        if not any(
            keyword in _normalize_text(line) for keyword in FUZZY_LABELS["total_gst"]
        ):
            continue
        value = _extract_gst_value(line)
        if value is not None:
            gst_values.append(value)
    if gst_values:
        return round(sum(gst_values), 2)
    return None


def is_pdf_upload(upload_file: UploadFile) -> bool:
    filename = (upload_file.filename or "").lower()
    content_type = (upload_file.content_type or "").lower()
    return filename.endswith(".pdf") or content_type in ALLOWED_PDF_MIME_TYPES


def extract_text_from_pdf(upload_file: UploadFile) -> str:
    upload_file.file.seek(0)

    extracted_parts: list[str] = []
    with pdfplumber.open(upload_file.file) as pdf_document:
        for page in pdf_document.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                extracted_parts.append(page_text.strip())

    upload_file.file.seek(0)
    return "\n\n".join(extracted_parts).strip()


def _call_groq_json(extracted_text: str) -> Dict[str, Any]:
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is not configured")

    client = Groq(api_key=GROQ_API_KEY)
    prompt = """
    You are a document analysis assistant. I will provide you a bill or invoice.
    Extract and return the following information in a clean, structured format:

    **Billing Party**
    - Company / provider name
    - Contact details (phone, email, website if present)
    - Address

    **Recipient**
    - Name
    - Account number / customer ID
    - Address

    **Bill Summary**
    - Bill / invoice number
    - Issue date
    - Due date
    - Billing period (if applicable)

    **Charges Breakdown**
    - List every line item with its description and amount
    - Subtotal
    - Taxes and fees (itemised)
    - Discounts or credits (if any)
    - Total amount due

    **Payment Information**
    - Accepted payment methods
    - Payment instructions or reference codes
    - Late payment penalty (if mentioned)

    **Flags & Notes**
    - Any overdue amount or previous balance
    - Unusual charges or one-time fees
    - Important notices or warnings on the bill
    exctracted text {extracted_text}
    """.replace("{extracted_text}", extracted_text).strip()

    response = client.chat.completions.create(
        model=GROQ_DEFAULT_MODEL,
        messages=[
            {
                "role": "system",
                "content": "Return only JSON. Do not include markdown or commentary.",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0,
    )

    content = response.choices[0].message.content or "{}"
    res =  _parse_json_response(content)
    print("response ", res)
    return res


def build_parse_payload(
    upload_file: UploadFile,
    extracted_text: str,
    *,
    use_ai: bool,
) -> Dict[str, Any]:
    structured_payload: Dict[str, Any] = {
        "client_name": None,
        "items": [],
        "total_gst": None,
        "used_ai": use_ai,
        "source": "pdfplumber",
        "message": None,
    }

    if not extracted_text.strip():
        structured_payload["message"] = "No readable text was extracted from the PDF."
        structured_payload["source"] = "pdfplumber"
        return structured_payload

    print("Extracted text length:", extracted_text)
    if not use_ai:
        lines = [line.strip() for line in extracted_text.splitlines() if line.strip()]
        structured_payload["client_name"] = _extract_client_name(lines)
        structured_payload["items"] = _extract_items(lines)
        structured_payload["total_gst"] = _extract_total_gst(lines)
        structured_payload["message"] = (
            "Structured locally using fuzzy keyword extraction."
        )
        structured_payload["source"] = "pdfplumber"
        return structured_payload

    try:
        parsed_payload = _call_groq_json(extracted_text)
        print("parsed_payload", parsed_payload)
        return parsed_payload
    except (AttributeError, KeyError, ValueError, json.JSONDecodeError, TypeError):
        lines = [line.strip() for line in extracted_text.splitlines() if line.strip()]
        structured_payload["client_name"] = _extract_client_name(lines)
        structured_payload["items"] = _extract_items(lines)
        structured_payload["total_gst"] = _extract_total_gst(lines)
        structured_payload["message"] = (
            "AI request failed; returned locally structured fallback data."
        )
        structured_payload["source"] = "pdfplumber"
        return structured_payload

    # structured_payload["client_name"] = parsed_payload.get("client_name")
    # structured_payload["total_gst"] = parsed_payload.get("total_gst")
    # structured_payload["items"] = parsed_payload.get("items", [])
    # structured_payload["source"] = "groq"
    # structured_payload["message"] = "Structured using Groq from extracted PDF text."
    # return structured_payload
