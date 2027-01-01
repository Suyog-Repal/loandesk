# LoanDesk

A copilot for NBFC credit officers. It will read an applicant's salary slips and bank statement, check them against a lending policy and draft a decision note. The officer makes the decision.

**In progress.** Working today, from the command line: reading the synthetic PDFs with a model on Groq, checking every value against the page, exact loan calculations, nine policy rules and a drafted note. Storage and the interface come next.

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

On macOS or Linux, use `.venv/bin/python`. The tests need no environment variables.

To run the development cases through the real model, copy `backend/.env.example` to `backend/.env`, set `GROQ_API_KEY`, and then:

```powershell
cd backend
.venv\Scripts\python evaluate.py A01 A10
```

Without case IDs it runs all eleven. Groq's free tier allows about one case a minute and 100 calls a day, and each case uses five or more.
To check the database connection, set `DATABASE_URL` in the same file and run `.venv\Scripts\python -m app.db`. Nothing is stored yet.

To rebuild the PDFs, run `backend\.venv\Scripts\python data\generate_pdfs.py` from the repository root.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Lending policy and formulas](docs/LENDING_POLICY.md)
- [Synthetic dataset](docs/DATASET.md)
