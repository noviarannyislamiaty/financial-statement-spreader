import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from spreader.synth import DEFAULT_COMPANIES, choose_labels, generate_financials, render_pdf  # noqa: E402


@pytest.fixture(scope="session")
def generated(tmp_path_factory):
    """Render every fictional company once per test session."""
    d = tmp_path_factory.mktemp("pdfs")
    out = []
    for spec in DEFAULT_COMPANIES:
        fin = generate_financials(spec)
        labels = choose_labels(spec)
        pdf = d / f"{spec.seed}.pdf"
        render_pdf(fin, pdf, labels=labels)
        out.append({"spec": spec, "fin": fin, "labels": labels, "pdf": pdf})
    return out


@pytest.fixture
def make_pdf(tmp_path):
    def _make(index=0, overrides=None, name="x.pdf"):
        spec = DEFAULT_COMPANIES[index]
        fin = generate_financials(spec)
        p = tmp_path / name
        render_pdf(fin, p, overrides=overrides)
        return fin, p
    return _make
