# LoanDesk

A copilot for NBFC credit officers. It reads an applicant's salary slips and bank statement, checks them against a lending policy and drafts a decision note. The officer makes the decision.

**In progress.** Working today: reading the synthetic PDFs with a model on Groq or, when Groq is not available, Gemini, checking every value against the page, exact loan calculations, nine policy rules, a drafted note, a REST API that stores applications, corrections, decisions and history in Postgres, and an interface with a dashboard, sample applicants, document upload, and a workspace that shows each figure beside its source page, lets the officer correct it, checks the policy again and records the final decision with its history. Visitors can use it as a guest, or sign in with Google to keep their work in an account.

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

On macOS or Linux, use `.venv/bin/python`. The tests need no environment variables. They start their own temporary Postgres and never use the configured one.

To run the development cases through the real model, copy `backend/.env.example` to `backend/.env`, set `GROQ_API_KEY`, and then:

```powershell
cd backend
.venv\Scripts\python evaluate.py A01 A10
```

Without case IDs it runs all eleven and saves the scores. Groq's free tier allows about one case a minute and 100 calls a day, and each case uses five or more. A run that reaches the limit continues where it stopped when started again. Results and more commands are in [docs/EVALUATION.md](docs/EVALUATION.md).

Google sign-in is off until `GOOGLE_CLIENT_ID` is set. The steps are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#4-google-sign-in). Add `COOKIE_SECURE=false` only if your browser refuses secure cookies on `http://localhost`.

To check the database connection, set `DATABASE_URL` in the same file and run `.venv\Scripts\python -m app.db`. For Neon, also set `DIRECT_DATABASE_URL`, which migrations use. Then create the tables and start the API:

```powershell
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn app.main:app --reload
```

With `npm run dev` also running, open http://localhost:5173, choose **Try Demo** and then a sample applicant.

The routes are described at http://localhost:8000/docs. Call `POST /api/session` there first.

To rebuild the PDFs, run `backend\.venv\Scripts\python data\generate_pdfs.py` from the repository root.

## Documentation

- [Evaluation: results, failures and limits](docs/EVALUATION.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Deployment to Render and Vercel](docs/DEPLOYMENT.md)
- [Lending policy and formulas](docs/LENDING_POLICY.md)
- [Synthetic dataset](docs/DATASET.md)
