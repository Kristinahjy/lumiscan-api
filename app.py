from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from uuid import uuid4
import json

app = FastAPI(title="Lumiscan Mock Extraction API", version="0.1.0")

# --- CORS (allow your frontend origins) ---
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
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- In-memory job store (MVP only) ---
JOB_STORE: Dict[str, Dict[str, Any]] = {}

# --- Pydantic models ---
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

# --- Minimal JSON Schema for the extraction result ---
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
    # A realistic mock tailored to nanocarrier extraction use-cases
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

@app.get("/v1/schemas/extraction")
def get_schema() -> Dict[str, Any]:
    return EXTRACTION_SCHEMA

@app.get("/v1/healthz")
def health() -> Dict[str, str]:
    return {"status": "ok"}

@app.post("/v1/extract", response_model=ExtractQueuedResponse)
async def extract_json(req: ExtractRequest):
    if req.source.type not in {"upload", "url", "doi"}:
        raise HTTPException(status_code=400, detail="source.type must be 'upload'|'url'|'doi'")

    job_id = f"job_{uuid4().hex[:12]}"
    # For MVP: immediately mark as succeeded with mock result
    JOB_STORE[job_id] = {
        "status": "succeeded",
        "result": make_mock_result()
    }
    return {"job_id": job_id, "status": "succeeded"}

@app.post("/v1/extract/upload")
async def extract_upload(
    fields: str = Form(..., description="JSON-encoded string list of fields"),
    options: Optional[str] = Form(None, description="JSON-encoded options"),
    file: UploadFile = File(...)
):
    # NOTE: MVP ignores file contents; in real build, persist file and process async
    try:
        fields_list = json.loads(fields)
        if options:
            _ = json.loads(options)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON in 'fields' or 'options': {e}")

    # Pretend we stored the file
    _ = await file.read()

    job_id = f"job_{uuid4().hex[:12]}"
    JOB_STORE[job_id] = {
        "status": "succeeded",
        "result": make_mock_result()
    }
    return {"job_id": job_id, "status": "succeeded"}

@app.get("/v1/extract/{job_id}")
async def get_job(job_id: str) -> Dict[str, Any]:
    job = JOB_STORE.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job_id not found")
    return {"job_id": job_id, **job}
