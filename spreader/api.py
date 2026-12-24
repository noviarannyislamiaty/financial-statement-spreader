"""Optional FastAPI service: POST a statement PDF, get the spread back as JSON.

Run: ``uvicorn spreader.api:app --port 8000`` then
``curl -X POST --data-binary @data/pdfs/<file>.pdf -H 'Content-Type: application/pdf' localhost:8000/spread``
"""
from __future__ import annotations

import math
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request

from .pipeline import process_pdf

app = FastAPI(title="Financial Statement Spreader (demo)", version="1.0.0")
MAX_BYTES = 10 * 1024 * 1024


def _clean(x):
    if isinstance(x, float) and math.isnan(x):
        return None
    return x


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/spread")
async def spread(request: Request) -> dict:
    body = await request.body()
    if not body.startswith(b"%PDF"):
        raise HTTPException(status_code=415, detail="Body must be a PDF file")
    if len(body) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="PDF too large")
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "upload.pdf"
        p.write_bytes(body)
        try:
            res = process_pdf(p)
        except Exception as exc:  # pragma: no cover - defensive
            raise HTTPException(status_code=422, detail=f"Could not parse PDF: {exc}") from exc
    sp = res["spread"]
    return {
        "company": sp.company,
        "years": sp.years,
        "spread": {c: {str(y): v for y, v in by.items()} for c, by in sp.values.items()},
        "ratios": {k: {str(y): _clean(v) for y, v in by.items()} for k, by in res["ratios"].items()},
        "covenants": [{"covenant": c.covenant.name, "year": c.year, "value": _clean(c.value),
                       "status": c.status} for c in res["covenants"]],
        "findings": [{"check": f.check, "severity": f.severity, "year": f.year,
                      "message": f.message} for f in res["findings"]],
        "lines_needing_review": [a["raw_label"] for a in sp.audit if a["needs_review"]],
    }
