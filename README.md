# Lumiscan Mock Extraction API (Starter)

A minimal **FastAPI** backend you can deploy today and wire to your Lumiscan UI.
It exposes a stable API contract and returns realistic **mock extraction results** so your
frontend is truly end-to-end while you build the real LLM pipeline.

## Endpoints

- `GET /v1/healthz` — health check
- `GET /v1/schemas/extraction` — JSON Schema for `result`
- `POST /v1/extract` — JSON request (URL/DOI)
- `POST /v1/extract/upload` — multipart upload (PDF file)
- `GET /v1/extract/{job_id}` — fetch job (status + result)

## Quickstart (Local)

```bash
# 1) Create & activate a virtualenv (macOS/Linux)
python -m venv .venv
source .venv/bin/activate
# (Windows)
# .\.venv\Scripts\activate

# 2) Install deps
pip install -r requirements.txt

# 3) Run the server
uvicorn app:app --reload --port 8000
# The API will be at http://127.0.0.1:8000
```

### Test it (no file)
```bash
curl -s -X POST http://127.0.0.1:8000/v1/extract \
  -H "Content-Type: application/json" \
  -d '{
    "source": {"type":"doi","value":"10.1234/mock.doi/5678"},
    "fields": ["paper_meta","formulation","characterization","in_vitro","in_vivo","safety","provenance"],
    "options": {"ocr": true, "tables": true}
  }' | jq .
```

### Test it (with file)
```bash
curl -s -X POST http://127.0.0.1:8000/v1/extract/upload \
  -F 'fields=["paper_meta","formulation","characterization"]' \
  -F "file=@/path/to/your/paper.pdf" | jq .
```

### Get the result
```bash
curl -s http://127.0.0.1:8000/v1/extract/<job_id> | jq .
```

## Frontend wiring (TypeScript/JS fetch)

```ts
// JSON (DOI/URL) flow
const startExtraction = async () => {
  const res = await fetch("https://YOUR-BACKEND-URL/v1/extract", {
    method: "POST",
    headers: {"Content-Type":"application/json"},
    body: JSON.stringify({
      source: { type: "doi", value: "10.1234/mock.doi/5678" },
      fields: ["paper_meta","formulation","characterization","in_vitro","in_vivo","safety","provenance"],
      options: { ocr: true, tables: true }
    })
  });
  const data = await res.json();
  const jobId = data.job_id;
  const got = await fetch(`https://YOUR-BACKEND-URL/v1/extract/${jobId}`);
  const job = await got.json();
  console.log(job.result);
};

// File upload flow
const uploadPdf = async (file) => {
  const form = new FormData();
  form.append("fields", JSON.stringify(["paper_meta","formulation","characterization"]));
  form.append("file", file);
  const res = await fetch("https://YOUR-BACKEND-URL/v1/extract/upload", {
    method: "POST",
    body: form
  });
  const { job_id } = await res.json();
  const got = await fetch(`https://YOUR-BACKEND-URL/v1/extract/${job_id}`);
  const job = await got.json();
  console.log(job.result);
};
```

## Deploy (Render.com example)

1. Push this folder to a new GitHub repo (e.g., `lumiscan-api`).
2. On Render, create a **New Web Service** → connect your repo.
3. Environment: Python 3.11+.
4. Build command: `pip install -r requirements.txt`
5. Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
6. Add your frontend origin (`https://lumiscan.lumineur.bio`) to the CORS list in `app.py`.
7. (Optional) Point `api.lumineur.bio` CNAME to your Render service URL.

> You can swap the mock for a real pipeline at any time without changing the UI:
> update the code that populates `JOB_STORE[job_id]["result"]`.
