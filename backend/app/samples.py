"""The development applicants, offered so that visitors can try the app. Hold-out cases are never read here."""

import json
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

FOLDER = Path(__file__).parents[2] / "data" / "development"


class Sample(NamedTuple):
    id: str
    purpose: str
    application: dict  # as ApplicationIn takes it

    def files(self) -> list[Path]:
        return sorted((FOLDER / "pdfs" / self.id).glob("*.pdf"))


@lru_cache
def samples() -> dict[str, Sample]:
    """Empty if the data folder is not deployed with the API."""
    if not (FOLDER / "applicants.json").exists():
        return {}
    data, answers = (json.loads((FOLDER / name).read_text(encoding="utf-8")) for name in ("applicants.json", "expected.json"))
    purposes = {c["id"]: c["purpose"] for c in answers["cases"]}
    return {
        a["id"]: Sample(a["id"], purposes[a["id"]], {**a["application"], "application_date": data["application_date"]})
        for a in data["applicants"]
    }
