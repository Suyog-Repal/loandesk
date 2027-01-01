"""Drafts the decision note from finished results. A draft that disagrees with them is replaced by a template."""

import json
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.documents import clean
from app.llm import LLMError, LLMProvider
from app.underwriting.models import Assessment, Model, Result
from app.underwriting.policy import inr

PROMPT = """You write the explanation in a draft credit note for a loan officer. The results you receive are final.
- Start with the opening_sentence, copied exactly. Then give the reasons in two to five plain sentences. One paragraph.
- Cite every rule whose result is not PASS by its ID, such as R4.
- A sentence with a figure must cite the rule that figure comes from, and may use only figures from the explanations of the rules it cites.
- Copy figures exactly with their ₹ or % sign. Never calculate, round, compare figures yourself or spell out a number.
- Never mention an outcome other than the one given, not even to say it does not apply. Do not repeat limits that lead to another outcome.
- Describe differences as points to review. Never suggest wrongdoing.
- Do not add facts, advice or conditions that are not in the results."""

_OUTCOMES = {
    "APPROVE": r"approv\w*|sanction\w*", "REFER": r"refer(?:s|red|ral|ring)?\b", "REJECT": r"reject\w*|declin\w*|den(?:y|ied|ial)\b",
}
_ACCUSATION = re.compile(r"fraud|tamper|forg(?:e|ed|ery|ing)\b|fake|dishonest|fabricat|falsif|suspicious", re.I)
_SPELLED = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:twen|thir|for|fif|six|seven|eigh|nine)ty"
    r"|hundred|thousand|lakhs?|lacs?|crores?|million|half|double|twice|k)\b", re.I)
_NUMBER = re.compile(r"(₹\s?)?(-?\d[\d,]*(?:\.\d+)?)(\s?%)?")
_COMPARED = re.compile(
    r"\b(?:(?P<more>exceed\w*|above|over|(?:more|greater|higher) than)|(?P<less>below|under|(?:less|lower) than|short of))\b", re.I)


_OPENING = {
    "APPROVE": "The draft recommendation is to approve this application.",
    "REFER": "The draft recommendation is to refer this application for review.",
    "REJECT": "The draft recommendation is to reject this application.",
}


class NoteAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recommendation: Literal["APPROVE", "REFER", "REJECT"]
    explanation: str


class Note(Model):
    text: str
    source: Literal["model", "template"]
    fallback_reason: str | None = None


def _numbers(text: str) -> set[tuple[str, Decimal]]:
    return {
        ("₹" if m[1] else "%" if m[3] else "", abs(Decimal(m[2].replace(",", "")))) for m in _NUMBER.finditer(text)
    }


def _compared_wrongly(sentence: str) -> bool:
    """Real figures can still make a false sentence: "₹90,000 exceeds the maximum of ₹2,00,000"."""
    for word in _COMPARED.finditer(sentence):
        before, after = list(_NUMBER.finditer(sentence, 0, word.start())), _NUMBER.search(sentence, word.end())
        if not before or not after or (before[-1][1] is None, before[-1][3] is None) != (after[1] is None, after[3] is None):
            continue
        left, right = (Decimal(m[2].replace(",", "")) for m in (before[-1], after))
        negated = re.search(r"\b(?:not|never|no)\b|n['’]t\b", sentence[before[-1].end():word.start()], re.I)
        if (left > right if word["more"] else left < right) == bool(negated):
            return True
    return False


def results_for_note(a: Assessment) -> str:
    """Everything the note model sees: no names, no document text, and no loose figures it could miscompare."""
    relevant = [r for r in a.rules if r.result != Result.PASS] or a.rules
    return json.dumps({
        "recommendation": a.recommendation,
        "opening_sentence": _OPENING[a.recommendation],
        "rules": [{"id": r.rule_id, "name": r.name, "result": r.result, "explanation": r.explanation} for r in relevant],
    }, ensure_ascii=False, indent=1)


def note_problem(answer: NoteAnswer, a: Assessment) -> str | None:
    text = clean(answer.explanation)
    if answer.recommendation != a.recommendation or not re.search(rf"\b(?:{_OUTCOMES[a.recommendation]})", text, re.I):
        return "it did not state the calculated recommendation"
    others = "|".join(words for outcome, words in _OUTCOMES.items() if outcome != a.recommendation)
    if re.search(rf"\b(?:{others})", text, re.I):
        return "it mentioned a different outcome"
    if re.search(rf"(?:\b(?:not|never|cannot|without|against)\b|n['’]t\b)[^.]{{0,40}}\b(?:{_OUTCOMES[a.recommendation]})", text, re.I):
        return "it contradicted the calculated recommendation"
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        allowed = set().union(*(_numbers(r.explanation) for r in a.rules if re.search(rf"\b{r.rule_id}\b", sentence)))
        values = {value for _, value in allowed}
        sentence = re.sub(r"\bR\d\b", "", sentence)
        used = _numbers(sentence)
        if _SPELLED.search(sentence) or any(n not in allowed if n[0] else n[1] not in values for n in used):
            return "it contained a figure that the cited rules do not support"
        if _compared_wrongly(sentence):
            return "it compared two figures wrongly"
    if any(r.result != Result.PASS and not re.search(rf"\b{r.rule_id}\b", text) for r in a.rules):
        return "it left out a rule that did not pass"
    if _ACCUSATION.search(text):
        return "its wording suggested wrongdoing"
    return None


def _template(a: Assessment) -> str:
    open_rules = [r for r in a.rules if r.result != Result.PASS]
    if not open_rules:
        return "All nine policy rules passed.\n" + "\n".join(f"- {r.rule_id} {r.name}: {r.explanation}" for r in a.rules)
    return "Rules that did not pass:\n" + "\n".join(
        f"- {r.rule_id} {r.name} ({r.result.replace('_', ' ').lower()}): {r.explanation}" for r in open_rules)


def _figures(a: Assessment) -> str:
    foir = None if a.foir_percent is None else f"{a.foir_percent.quantize(Decimal('0.01'), ROUND_HALF_UP)}%"
    shown = {
        "Proposed EMI": inr(a.proposed_emi),
        "net monthly income": a.net_monthly_income is not None and inr(a.net_monthly_income),
        "FOIR": foir,
        "eligible amount": a.eligible_amount is not None and inr(a.eligible_amount),
    }
    return ", ".join(f"{k}: {v or 'not available'}" for k, v in shown.items()) + "."


def draft_note(a: Assessment, observations: list[str], llm: LLMProvider) -> Note:
    try:
        answer = llm.complete(PROMPT, results_for_note(a), NoteAnswer)
        problem = note_problem(answer, a)
    except LLMError as error:
        problem = str(error)
    body = _template(a) if problem else clean(answer.explanation)
    # Code writes the outcome, the key figures and the closing line, so they never depend on the model.
    text = f"Draft recommendation: {a.recommendation.title()}\n{_figures(a)}\n\n{body}"
    if observations:
        text += "\n\nPoints for the officer:\n" + "\n".join(f"- {o}" for o in observations)
    text += f"\n\nSynthetic policy {a.policy_version}. The credit officer makes the decision."
    return Note(text=text, source="template" if problem else "model", fallback_reason=problem)
