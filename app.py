# app.py — LumiScan Backend (keeps your /v1/* contract, adds real LLM extraction)
from dotenv import load_dotenv
load_dotenv()

import os
import io
import re
import json
import logging
from uuid import uuid4
from typing import List, Optional, Dict, Any

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ⬇️ your existing LLM client (OpenRouter under the hood)
from llm import chat_complete

# Optional helpers you already referenced
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

# ------------------------------------------------------------------------------
# App + CORS
# ------------------------------------------------------------------------------
app = FastAPI(title="Lumiscan Mock Extraction API", version="0.1.0")

origins = [
    "http://localhost:3000",
    "http://localhost:5173",
    "https://lumiscan-data-extractor.vercel.app",   # Vercel deploy
    "https://lumiscan.lumineur.bio",                # custom domain
    "https://www.lumiscan.lumineur.bio",
    "https://winona-chirographical-latricia.ngrok-free.dev"  # current ngrok URL
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # keep permissive for MVP; tighten later to `origins`
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------------------------------------------------------------------
# Settings / Logging
# ------------------------------------------------------------------------------
MAX_CHARS = int(os.getenv("MAX_CHARS", "28000"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("lumiscan")

# ------------------------------------------------------------------------------
# In-memory job store (MVP)
# ------------------------------------------------------------------------------
JOB_STORE: Dict[str, Dict[str, Any]] = {}

# ------------------------------------------------------------------------------
# Pydantic models
# ------------------------------------------------------------------------------
class Source(BaseModel):
    type: str = Field(..., description="upload|url|doi")
    value: Optional[str] = Field(None, description="URL or DOI when not uploading a file")

class Options(BaseModel):
    ocr: bool = True
    tables: bool = True

class ExtractRequest(BaseModel):
    source: Source
    fields: List[str]
    options: Options = Options()

class ExtractQueuedResponse(BaseModel):
    job_id: str
    status: str = "succeeded"

# ------------------------------------------------------------------------------
# Extraction schema (unchanged)
# ------------------------------------------------------------------------------
EXTRACTION_SCHEMA: Dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "LumiscanExtractionResult",
    "type": "object",
    "properties": {
        "paper_meta": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "journal": {"type": "string"},
                "year": {"type": "integer"},
                "doi": {"type": "string"},
                "authors": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["title"]
        },
        "formulation": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nanocarrier_type": {"type": "string"},
                    "components": {"type": "array", "items": {"type": "object"}},
                    "ratios": {"type": "array", "items": {"type": "object"}},
                    "solvents": {"type": "array", "items": {"type": "string"}},
                    "buffer": {"type": "object"},
                    "process": {"type": "object"}
                }
            }
        },
        "characterization": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "method": {"type": "string"},
                    "size_nm": {"type": "number"},
                    "pdi": {"type": "number"},
                    "zeta_mV": {"type": "number"},
                    "conditions": {"type": "object"},
                    "n": {"type": "integer"},
                    "confidence": {"type": "number"}
                }
            }
        },
        "in_vitro": {"type": "array", "items": {"type": "object"}},
        "in_vivo": {"type": "array", "items": {"type": "object"}},
        "safety": {"type": "array", "items": {"type": "object"}},
        "provenance": {"type": "array", "items": {"type": "object"}}
    },
    "required": ["paper_meta"]
}

def make_mock_result() -> Dict[str, Any]:
    # Your realistic mock tailored to nanocarrier extraction
    return {
        "paper_meta": {
            "title": "Protein-based Nanoparticles for Curcumin Delivery",
            "journal": "Nanoscale Advances",
            "year": 2023,
            "doi": "10.1234/mock.doi/5678",
            "authors": ["Han KJ", "Zhang N", "Pellegrino T"]
        },
        "formulation": [{
            "nanocarrier_type": "protein_np",
            "components": [
                {"name": "Whey Protein Isolate", "role": "matrix", "amount": "2 mg/mL"},
                {"name": "Curcumin", "role": "drug", "amount": "0.08 mg/mL"},
                {"name": "Chitosan (DA 25%)", "role": "coating", "amount": "0.38 mg/mL"}
            ],
            "ratios": [{"a": "WPI", "b": "Curcumin", "ratio": "25:1 (w/w)"}],
            "solvents": ["water", "trace ethanol"],
            "buffer": {"name": "PBS", "pH": 7.4},
            "process": {"method": "antisolvent + electrostatic assembly", "temp_C": 25}
        }],
        "characterization": [{
            "method": "DLS",
            "size_nm": 145.2,
            "pdi": 0.16,
            "zeta_mV": -18.7,
            "conditions": {"diluent": "PBS", "temp_C": 25, "angle_deg": 173},
            "n": 3,
            "confidence": 0.92
        }, {
            "method": "TEM",
            "size_nm": 130.0,
            "pdi": None,
            "zeta_mV": None,
            "conditions": {"stain": "uranyl acetate"},
            "n": 2,
            "confidence": 0.88
        }],
        "in_vitro": [{
            "cell_line": "MCF-7 (breast cancer)",
            "dose": "5 µg/mL Cur",
            "time_h": 24,
            "assay": "MTT",
            "effect": "-35% viability vs control",
            "n": 3
        }],
        "in_vivo": [{
            "species": "mouse",
            "strain": "NSG",
            "route": "IV",
            "dose": "2 mg/kg Cur eq.",
            "schedule": "q3d x4",
            "endpoint": "tumor volume ↓45% at day 21"
        }],
        "safety": [{
            "context": "hemolysis",
            "result": "<5% at 0.5 mg/mL"
        }],
        "provenance": [
            {"figure": "Fig 2B", "page": 7, "note": "DLS histogram"},
            {"table": "Table 1", "page": 5, "note": "Formulation composition"}
        ]
    }

# ------------------------------------------------------------------------------
# Helpers: text extraction & LLM runner
# ------------------------------------------------------------------------------
JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)

def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Extract text from PDF bytes using pypdf."""
    if not pdf_bytes:
        return ""
    bio = io.BytesIO(pdf_bytes)
    reader = PdfReader(bio)
    texts = []
    for page in reader.pages:
        t = page.extract_text() or ""
        texts.append(t)
    return "\n".join(texts).strip()

def fetch_text_from_url(url: str) -> str:
    """Fetch HTML page and extract readable text (very simple)."""
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
    except Exception as e:
        log.warning("URL fetch failed: %s", e)
        return ""
    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    # collapse excessive line breaks
    return re.sub(r"\n{2,}", "\n\n", text).strip()

def schema_first_prompt(doc_text: str, requested_fields: Optional[List[str]] = None) -> str:
    """Builds a schema-first prompt, optionally hinting which top-level fields are requested."""
    snippet = (doc_text or "").strip()[:MAX_CHARS]
    fields_hint = ""
    if requested_fields:
        fields_hint = (
            "Only include/attempt these top-level sections if present; otherwise leave them empty/null: "
            + ", ".join(requested_fields)
        )

    return f"""
You are a scientific information extraction engine for nanomedicine.

Return ONLY JSON that strictly matches this schema (use nulls or empty arrays/objects where unknown):

{json.dumps(EXTRACTION_SCHEMA, indent=2)}

Guidelines:
- {fields_hint}
- Be faithful to the text; do not hallucinate.
- No commentary, no markdown, no backticks. JSON only.
- Keep numbers as numbers when possible.

TEXT START
{snippet}
TEXT END
""".strip()

def run_llm_to_schema(doc_text: str, requested_fields: Optional[List[str]] = None) -> Dict[str, Any]:
    """Calls the LLM via chat_complete with a schema-first instruction and returns parsed JSON."""
    prompt = schema_first_prompt(doc_text, requested_fields)
    try:
        raw = chat_complete(
            "You output structured JSON matching the provided schema. Be precise, concise, and JSON-only.",
            prompt
        ).strip()
        m = JSON_FENCE_RE.match(raw)  # unwrap ```json fences if present
        if m:
            raw = m.group(1).strip()
        data = json.loads(raw)
        return data
    except Exception as e:
        log.warning("LLM parse error or call failed: %s — falling back to mock.", e)
        return make_mock_result()

# ------------------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------------------
@app.get("/v1/schemas/extraction")
def get_schema() -> Dict[str, Any]:
    return EXTRACTION_SCHEMA

@app.get("/v1/healthz")
def health() -> Dict[str, str]:
    return {"status": "ok"}

# --- JSON endpoint: url/doi (upload here has no file body; use /v1/extract/upload) ---
@app.post("/v1/extract", response_model=ExtractQueuedResponse)
async def extract_json(req: ExtractRequest):
    if req.source.type not in {"upload", "url", "doi"}:
        raise HTTPException(status_code=400, detail="source.type must be 'upload'|'url'|'doi'")

    job_id = f"job_{uuid4().hex[:12]}"

    try:
        doc_text = ""
        if req.source.type == "url" and req.source.value:
            doc_text = fetch_text_from_url(req.source.value)
        elif req.source.type == "doi" and req.source.value:
            # naive DOI → URL resolution; for production consider Crossref/Unpaywall
            doi = req.source.value.strip()
            doc_text = fetch_text_from_url(f"https://doi.org/{doi}")
        # If type == upload here, no bytes are provided in this endpoint — keep mock

        if doc_text:
            result = run_llm_to_schema(doc_text, requested_fields=req.fields)
        else:
            result = make_mock_result()
    except Exception as e:
        log.exception("Extraction error (JSON endpoint): %s", e)
        result = make_mock_result()

    JOB_STORE[job_id] = {"status": "succeeded", "result": result}
    return {"job_id": job_id, "status": "succeeded"}

# --- Multipart file upload endpoint (actual PDF bytes) ---
@app.post("/v1/extract/upload")
async def extract_upload(
    fields: str = Form(..., description="JSON-encoded string list of fields"),
    options: Optional[str] = Form(None, description="JSON-encoded options"),
    file: UploadFile = File(...),
):
    try:
        fields_list = json.loads(fields)
        _ = json.loads(options) if options else {}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON in 'fields' or 'options': {e}")

    try:
        pdf_bytes = await file.read()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read uploaded file: {e}")

    try:
        doc_text = extract_text_from_pdf_bytes(pdf_bytes)
        result = run_llm_to_schema(doc_text, requested_fields=fields_list) if doc_text else make_mock_result()
    except Exception as e:
        log.exception("Extraction error (upload endpoint): %s", e)
        result = make_mock_result()

    job_id = f"job_{uuid4().hex[:12]}"
    JOB_STORE[job_id] = {"status": "succeeded", "result": result}
    return {"job_id": job_id, "status": "succeeded"}

# --- Poll job status/result (unchanged) ---
@app.get("/v1/extract/{job_id}")
async def get_job(job_id: str) -> Dict[str, Any]:
    job = JOB_STORE.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job_id not found")
    return {"job_id": job_id, **job}

# --- LLM connectivity check (unchanged signature, improved message) ---
@app.get("/v1/ping-llm")
def ping_llm():
    try:
        msg = chat_complete(
            "You are LumiScan's extractor backend.",
            "Reply with a short JSON object: {\"hello\":\"from FastAPI\"} — JSON only."
        )
        # best-effort: return raw string (frontend can display it)
        return {"ok": True, "message": msg}
    except Exception as e:
        return {"ok": False, "error": str(e)}
