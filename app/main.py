from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import JSONResponse

from app.types.types import ResponseBody
from app.utils import (
    build_parse_payload,
    extract_text_from_pdf,
    is_pdf_upload,
)

app = FastAPI()

PARSE_RESPONSE_EXAMPLE = {
    "client_name": None,
    "items": [],
    "total_gst": None,
    "used_ai": True,
    "source": "groq",
    "message": "Structured using Groq from extracted PDF text.",
}


@app.get("/")
def health_check():
    return {"status": "ok"}


@app.post(
    "/parse"
)
async def parse_pdf(input_pdf: UploadFile = File(...), use_ai: bool = Form(False)):
    if not input_pdf:
        return JSONResponse(content={"error": "No PDF file provided"}, status_code=400)

    if not is_pdf_upload(input_pdf):
        return JSONResponse(content={"error": "File must be a PDF"}, status_code=400)

    extracted_text = extract_text_from_pdf(input_pdf)
    if not extracted_text and not use_ai:
        return JSONResponse(
            content={
                "error": "No text could be extracted from the PDF. Set use_ai=true to use the AI fallback."
            },
            status_code=422,
        )

    payload = build_parse_payload(
        input_pdf,
        extracted_text,
        use_ai=use_ai,
    )
    print("payload", payload)
    return payload
    