# LoanDesk

A copilot for NBFC credit officers. It will read an applicant's salary slips and bank statement, check them against a lending policy and draft a decision note. The officer makes the decision.

**In progress.** Working today: synthetic applicants and PDFs, exact loan calculations, and nine policy rules with tests. Document reading, storage and the interface come next.

The lending policy and every applicant are synthetic. Do not use this for real credit decisions or with real documents.

## Run

Needs Python 3.13 and Node 22 or 24.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
.venv\Scripts\python -m uvicorn app.main:app --reload
```

```powershell
cd frontend
npm ci
npm test
npm run dev
```

On macOS or Linux, use `.venv/bin/python`. No environment variables are needed yet. To rebuild the PDFs, run `backend\.venv\Scripts\python data\generate_pdfs.py` from the repository root.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Lending policy and formulas](docs/LENDING_POLICY.md)
- [Synthetic dataset](docs/DATASET.md)
