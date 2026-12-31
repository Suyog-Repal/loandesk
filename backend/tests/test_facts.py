from datetime import date
from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from app.underwriting.facts import match_emis
from app.underwriting.models import Application, Transaction
from app.underwriting.policy import assess


def change(item, **values):
    return item.model_copy(update=values)


def rebuild(statement, rows):
    """Recalculates printed balances so that only the intended change is tested."""
    balance, out = statement.opening_balance, []
    for row in sorted(rows, key=lambda r: r.date):
        balance += row.amount
        out.append(change(row, balance=balance))
    return change(statement, transactions=tuple(out), closing_balance=balance)


def emi_row(day, party, amount):
    return Transaction(date=day, description="x", amount=D(-amount), balance=None, kind="emi", party=party)


def test_clean_case_has_no_gaps(case, derive):
    facts = derive(case("A01"))
    assert (facts.missing, facts.inconsistencies) == ({}, ())


# Missing and unreadable data

def test_no_documents_gives_no_financial_facts(case, derive):
    app, _, _ = case("A01")
    f = derive((app, [], None))
    assert f.income_total is f.existing_emis is f.average_balance is f.bounce_count is f.employment_months is None
    assert set(f.missing) == {"net_monthly_income", "existing_emis", "average_balance", "bounce_count", "employment_months", "identity"}


@pytest.mark.parametrize("update", [
    {"period_start": date(2026, 10, 2)}, {"period_end": date(2026, 12, 30)}, {"all_pages_readable": False},
])
def test_an_incomplete_statement_hides_every_statement_figure(case, derive, update):
    app, slips, st = case("A01")
    f = derive((app, slips, change(st, **update)))
    assert f.income_total is f.existing_emis is f.average_balance is f.bounce_count is None


def test_an_unreadable_balance_is_missing_but_not_an_inconsistency(case, derive):
    app, slips, st = case("A01")
    rows = (change(st.transactions[0], balance=None), *st.transactions[1:])
    f = derive((app, slips, change(st, transactions=rows)))
    assert f.bounce_count is None and f.inconsistencies == ()


@pytest.mark.parametrize("drop", [0, 7, -1])
def test_a_dropped_row_is_noticed(case, derive, drop):
    """If extraction skips a row anywhere, 'no bounces' must not be reported."""
    app, slips, st = case("A01")
    rows = list(st.transactions)
    del rows[drop]
    f = derive((app, slips, change(st, transactions=tuple(rows))))
    assert f.bounce_count is f.average_balance is f.existing_emis is None
    assert len(f.inconsistencies) == 1


def test_rows_out_of_date_order_are_noticed(case, derive):
    app, slips, st = case("A01")
    rows = (change(st.transactions[0], date=date(2026, 12, 31)), *st.transactions[1:])
    assert "out of order" in derive((app, slips, change(st, transactions=rows))).inconsistencies[0]


@pytest.mark.parametrize("month", [0, 1, 2])
def test_each_missing_slip_blocks_income(case, derive, month):
    app, slips, st = case("A01")
    for remaining in (slips[:month] + slips[month + 1:], [change(s, net_pay=None) if i == month else s for i, s in enumerate(slips)]):
        f = derive((app, remaining, st))
        assert f.income_total is None and "salary slip" in f.missing["net_monthly_income"]


def test_duplicate_slips_are_fine_unless_they_conflict(case, derive):
    app, slips, st = case("A01")
    assert derive((app, [*slips, slips[0]], st)).missing == {}
    f = derive((app, [*slips, change(slips[0], net_pay=D(1))], st))
    assert "conflicting copies" in f.missing["net_monthly_income"]


def test_a_month_without_a_salary_credit_blocks_income(case, derive):
    app, slips, st = case("A01")
    rows = [change(r, kind="other") if r.kind == "salary" and r.date.month == 11 else r for r in st.transactions]
    f = derive((app, slips, change(st, transactions=tuple(rows))))
    assert f.income_total is None and "Nov 2026" in f.missing["net_monthly_income"]


def test_unanswered_emi_question_differs_from_none(case, derive):
    app, slips, st = case("A04")
    assert derive((app, slips, st)).existing_emis == 0
    assert derive((change(app, declared_emis=None), slips, st)).existing_emis is None


# Income

@pytest.mark.parametrize("net, disputed", [("88888.88", False), ("88888.89", True), ("72727.27", True), ("72727.28", False), ("80000", False)])
def test_salary_difference_is_measured_against_the_slip(case, derive, net, disputed):
    # Bank credit is 80,000. 10% of 88,888.88 is just enough to cover the gap.
    app, slips, st = case("A01")
    f = derive((app, [change(slips[0], net_pay=D(net)), *slips[1:]], st))
    assert f.income_disputed is disputed and bool(f.inconsistencies) is disputed


@pytest.mark.parametrize("credit, disputed", [("72000.01", False), ("72000", False), ("71999.99", True)])
def test_a_salary_difference_of_exactly_ten_percent_passes(case, derive, credit, disputed):
    app, slips, st = case("A01")
    rows = [change(r, amount=D(credit)) if r.kind == "salary" else r for r in st.transactions]
    assert derive((app, slips, rebuild(st, rows))).income_disputed is disputed


def test_income_uses_the_lower_source(case, derive):
    app, slips, st = case("A01")
    assert derive((app, [change(slips[0], net_pay=D(81000)), *slips[1:]], st)).income_total == 240000
    assert derive((app, [change(slips[0], net_pay=D(79000)), *slips[1:]], st)).income_total == 239000


# Existing EMIs

@pytest.mark.parametrize("declared, observed, left", [
    ([5000], [5001], ([], [])), ([5000], ["5001.01"], ([5000], ["5001.01"])),
    ([5000, 5000], [5000], ([5000], [])), ([5000], [5000, 5000], ([], [5000])),
    ([5001, 5000], [5000, 4999], ([], [])), ([], [], ([], [])),
])
def test_match_emis(declared, observed, left):
    got = match_emis([D(x) for x in declared], [D(x) for x in observed], D(1))
    assert got == tuple([D(x) for x in side] for side in left)


def test_a_bounced_and_repeated_emi_counts_once(case, derive):
    f = derive(case("A11"))
    assert (f.observed_emis, f.existing_emis, f.bounce_count) == ((D(7000),), 7000, 3)


def test_a_bounced_emi_that_is_never_repaid_is_still_owed(case, derive):
    app, slips, st = case("A11")
    rows = [r for r in st.transactions if not (r.date == date(2026, 12, 8) and r.kind == "emi")]
    assert derive((app, slips, rebuild(st, rows))).existing_emis == 7000


def test_two_equal_loans_from_one_lender_count_twice(case, derive):
    app, slips, st = case("A01")
    extra = [emi_row(date(2026, m, 6), "KAVERI AUTO LOAN", 8000) for m in (10, 11, 12)]
    f = derive((change(app, declared_emis=(D(8000), D(8000))), slips, rebuild(st, [*st.transactions, *extra])))
    assert f.existing_emis == 16000 and not f.emis_disputed


def test_an_emi_that_stops_needs_the_officer(case, derive):
    app, slips, st = case("A01")
    rows = [*st.transactions, emi_row(date(2026, 10, 6), "OLD LOAN", 3000)]
    f = derive((app, slips, rebuild(st, rows)))
    assert f.existing_emis is None and "paid earlier" in f.missing["existing_emis"]


def test_a_declared_emi_that_is_not_seen_is_still_counted(case, derive):
    app, slips, st = case("A01")
    f = derive((change(app, declared_emis=(D(8000), D(2500))), slips, st))
    assert f.existing_emis == 10500 and f.emis_disputed


# Identity and wording

def test_names_ignore_case_and_spacing(case, derive):
    app, slips, st = case("A01")
    assert derive((change(app, name="  ANANYA   deshmukh "), slips, st)).inconsistencies == ()


@pytest.mark.parametrize("field, value", [("employee_name", "Someone Else"), ("employer", "Other Ltd"), ("salary_account_last4", "0000")])
def test_identity_differences_refer(case, derive, policy, field, value):
    app, slips, st = case("A01")
    docs = app, [change(slips[0], **{field: value}), *slips[1:]], st
    assert assess(app, derive(docs), policy).recommendation == "REFER"
    docs = app, [change(slips[0], **{field: None}), *slips[1:]], st
    f = derive(docs)
    assert f.inconsistencies == () and "identity" in f.missing


@pytest.mark.parametrize("joined", [None, date(2020, 1, 1), date(2027, 1, 5)])
def test_doubtful_joining_dates_give_no_employment_length(case, derive, joined):
    app, slips, st = case("A01")
    changed = [change(slips[0], joining_date=joined), *slips[1:]] if joined != date(2027, 1, 5) else [change(s, joining_date=joined) for s in slips]
    assert derive((app, changed, st)).employment_months is None


def test_inconsistencies_never_allege_fraud(case, derive, policy):
    for case_id in ("A06", "A07", "A10"):
        docs = case(case_id)
        text = " ".join(r.explanation for r in assess(docs[0], derive(docs), policy).rules).lower()
        assert not any(word in text for word in ("fraud", "tamper", "forg", "fake", "dishonest"))


# Invalid inputs

@pytest.mark.parametrize("field, value", [
    ("requested_amount", 300000.0), ("requested_amount", "0"), ("requested_amount", "-5"), ("requested_amount", "NaN"),
    ("requested_amount", "1.001"), ("tenure_months", 12.5), ("tenure_months", 0), ("date_of_birth", date(2027, 1, 4)),
    ("declared_emis", ["0"]), ("name", ""),
])
def test_invalid_applications_are_refused(application, field, value):
    with pytest.raises(ValidationError):
        Application.model_validate(application.model_dump() | {field: value})


@pytest.mark.parametrize("values", [
    {"amount": "0"}, {"amount": 12.5}, {"kind": "emi", "amount": "500", "party": "L"}, {"kind": "emi", "amount": "-500"},
    {"kind": "salary", "amount": "-500"}, {"kind": "bounce", "amount": "-500"}, {"kind": "unknown"},
])
def test_invalid_transactions_are_refused(values):
    base = {"date": "2026-10-05", "description": "x", "amount": "100", "balance": "100", "kind": "other"}
    Transaction.model_validate(base)
    with pytest.raises(ValidationError):
        Transaction.model_validate(base | values)
