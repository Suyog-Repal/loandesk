"""Documents in, explained draft recommendation out. The model reads and drafts; code checks, calculates and decides."""

from collections.abc import Sequence
from decimal import Decimal
from typing import Literal

from app.documents import DocumentError, Evidence, parse_pdf
from app.extraction import PROMPT_VERSION, Reading, read_slip, read_statement
from app.llm import LLMProvider
from app.notes import Note, draft_note
from app.underwriting.calculations import statement_months
from app.underwriting.facts import derive_facts
from app.underwriting.models import Application, Assessment, Facts, Model
from app.underwriting.patterns import transaction_patterns
from app.underwriting.policy import Policy, assess

INSTRUCTION_ISSUE = "A document contains text that tries to instruct the reader."


class Document(Model):
    name: str
    type: Literal["salary_slip", "bank_statement"]
    content: bytes


class FactRecord(Model):
    key: str
    value: Decimal | int | None
    status: Literal["verified", "unverified", "missing"]
    reason: str | None
    evidence: tuple[Evidence, ...]


class DocumentProblem(Model):
    document: str
    message: str


class Underwriting(Model):
    facts: Facts
    records: tuple[FactRecord, ...]
    assessment: Assessment
    observations: tuple[str, ...]  # for the officer; they do not affect the recommendation
    problems: tuple[DocumentProblem, ...]
    instruction_evidence: tuple[Evidence, ...]
    note: Note
    provider: str
    model: str
    prompt_version: str


def _read(documents: Sequence[Document], application: Application, llm: LLMProvider) -> tuple[list[Reading], list[Reading]]:
    slips: list[Reading] = []
    statements: list[Reading] = []
    for doc in sorted(documents, key=lambda d: d.type, reverse=True):  # slips first: they name the employer
        target = slips if doc.type == "salary_slip" else statements
        try:
            pages = parse_pdf(doc.name, doc.content)
        except DocumentError as error:
            target.append(Reading(doc.name, problems=[str(error)]))
            continue
        if doc.type == "salary_slip":
            target.append(read_slip(doc.name, pages, llm))
        else:
            employers = [application.employer, *(s.record.employer for s in slips if s.record and s.record.employer)]
            target.append(read_statement(doc.name, pages, llm, employers))
    return slips, statements


def _records(
    facts: Facts, assessment: Assessment, slips: list[Reading], statement: Reading | None, policy: Policy, applied
) -> tuple[FactRecord, ...]:
    window = statement_months(applied, policy.statement_months)
    slips = [s for s in slips if s.record and s.record.month in window]
    rows = []
    if statement and statement.record:
        rows = [(r, e) for r, e in zip(statement.record.transactions, statement.row_evidence, strict=True) if r.date.replace(day=1) in window]
    header = statement.evidence if statement else {}
    # "None found" rests on the whole statement, so the period and balances are its evidence.
    whole = [header[k] for k in ("period_start", "period_end", "opening_balance", "closing_balance") if k in header]

    def quoted(key: str) -> list[Evidence]:
        return [s.evidence[key] for s in slips if key in s.evidence]

    def of(*kinds: str, month=None) -> list[Evidence]:
        return [e for r, e in rows if r.kind in kinds and month in (None, r.date.replace(day=1))]

    found = {
        "net_monthly_income": (assessment.net_monthly_income, quoted("net_pay") + of("salary")),
        "existing_emis": (facts.existing_emis, of("emi", month=window[-1]) or whole),
        "average_balance": (facts.average_balance, whole + [e for _, e in rows]),
        "bounce_count": (facts.bounce_count, of("bounce") or whole),
        "employment_months": (facts.employment_months, quoted("joining_date")),
    }
    statement_doubt = bool(statement and (statement.problems or facts.inconsistencies))
    return tuple(
        FactRecord(
            key=key, value=value, reason=facts.missing.get(key), evidence=tuple(evidence),
            # Something was there but could not be relied on, as against nothing there at all.
            status="verified" if value is not None else "unverified" if evidence and (statement_doubt or key == "employment_months") else "missing",
        )
        for key, (value, evidence) in found.items()
    )


def underwrite(application: Application, documents: Sequence[Document], llm: LLMProvider, policy: Policy) -> Underwriting:
    slips, statements = _read(documents, application, llm)
    readings = [*slips, *statements]
    # shortcut: one statement per application, merge several when separate monthly statements are accepted.
    statement = statements[0] if len(statements) == 1 else None
    if len(statements) > 1:
        for s in statements:
            s.problems.append("More than one bank statement was supplied, so none was used.")
    slip_records = [s.record for s in slips if s.record]
    facts = derive_facts(application, slip_records, statement.record if statement else None, policy)

    # An upload that could not be read, or that carries instructions, counts even if it was not needed.
    update = {}
    if any(r.record is None for r in readings) or len(statements) > 1:
        update["missing"] = facts.missing | {"documents": "an uploaded document could not be read or used"}
    instructions = tuple(r.instruction for r in readings if r.instruction)
    if instructions and INSTRUCTION_ISSUE not in facts.inconsistencies:
        update["inconsistencies"] = (*facts.inconsistencies, INSTRUCTION_ISSUE)
    facts = facts.model_copy(update=update)

    assessment = assess(application, facts, policy)
    observations: list[str] = []
    if statement and statement.record:
        window = statement_months(application.application_date, policy.statement_months)
        rows = [r for r in statement.record.transactions if r.date.replace(day=1) in window]
        observations = transaction_patterns(rows, [application.employer, *(s.employer for s in slip_records if s.employer)])
    return Underwriting(
        facts=facts, assessment=assessment, observations=tuple(observations), instruction_evidence=instructions,
        records=_records(facts, assessment, slips, statement, policy, application.application_date),
        problems=tuple(DocumentProblem(document=r.document, message=p) for r in readings for p in r.problems),
        note=draft_note(assessment, observations, llm),
        provider=llm.name, model=llm.model, prompt_version=PROMPT_VERSION,
    )
