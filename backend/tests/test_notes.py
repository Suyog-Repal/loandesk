import pytest

from app.notes import NoteAnswer, draft_note
from app.underwriting.policy import assess
from test_facts import change


class Says:
    name = model = "fake"

    def __init__(self, text, recommendation="REFER"):
        self.answer = NoteAnswer(recommendation=recommendation, explanation=text)

    def complete(self, system, content, schema):
        self.seen = content
        return self.answer


@pytest.fixture
def referred(application, facts, policy):
    """FOIR 5.70%, two bounces: only R4 refers."""
    return assess(application, change(facts, bounce_count=2), policy)


@pytest.mark.parametrize("text", [
    "This file is referred under R4 because 2 payments bounced in 3 months.",
    "Refer. Under R4 there were 2 in 3 months, and R2 shows net monthly income of ₹60,000.00.",
    "Refer under R4. Under R2, income of ₹60,000 is not below the minimum of ₹25,000.",
])
def test_a_faithful_note_is_used(referred, text):
    note = draft_note(referred, [], Says(text))
    assert (note.source, note.fallback_reason) == ("model", None) and text in note.text
    assert note.text.startswith("Draft recommendation: Refer")


@pytest.mark.parametrize("text, recommendation, reason", [
    ("Approve. R4 is minor.", "APPROVE", "calculated recommendation"),
    ("Refer under R4, although approval is reasonable.", "REFER", "different outcome"),
    ("There is no need to worry about R4.", "REFER", "calculated recommendation"),
    ("This should not be referred under R4.", "REFER", "contradicted"),
    ("Refer under R4. Income is ₹65,000.", "REFER", "figure"),
    ("Refer under R4. FOIR is 60,000%.", "REFER", "figure"),  # a rupee figure used as a percentage
    ("Refer under R4. There were three bounces.", "REFER", "figure"),
    ("Refer under R4. The loan is 3 lakh.", "REFER", "figure"),
    ("Refer under R4. The EMI of ₹10,253 exceeds the income of ₹60,000.", "REFER", "figure"),  # real figures, false claim
    ("Refer under R4. Income of ₹60,000 is too low under R1.", "REFER", "figure"),
    ("Refer under R4. Under R2, income of ₹60,000 is below the minimum of ₹25,000.", "REFER", "compared two figures wrongly"),
    ("Refer under R4. Under R2, the minimum of ₹25,000 exceeds income of ₹60,000.", "REFER", "compared two figures wrongly"),
    ("Refer under R4. Under R2, income of ₹60,000 is not above the minimum of ₹25,000.", "REFER", "compared two figures wrongly"),
    ("Refer because payments bounced.", "REFER", "left out a rule"),
    ("Refer under R4. This looks like fraud.", "REFER", "wrongdoing"),
])
def test_an_unfaithful_note_is_replaced(referred, text, recommendation, reason):
    note = draft_note(referred, [], Says(text, recommendation))
    assert note.source == "template" and reason in note.fallback_reason
    assert text not in note.text and "R4 Bounced payments (refer): 2 in 3 months" in note.text
    assert note.text.startswith("Draft recommendation: Refer")
