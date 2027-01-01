"""Builds the synthetic PDFs. Every person, employer and bank is invented.

Usage, from the repository root: backend/.venv/Scripts/python data/generate_pdfs.py [holdout]
Development cases use layout A. Hold-out cases use layout B, which was not seen while the prompts were written.
"""

import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pymupdf

MARK = "SYNTHETIC: NOT A REAL DOCUMENT"
WIDTH, HEIGHT = 595, 842  # A4
LEFT, RIGHT = 42, WIDTH - 42
INK, SOFT, RULE = (0.13, 0.15, 0.2), (0.4, 0.42, 0.47), (0.78, 0.8, 0.84)


def money(value: str | Decimal) -> str:
    whole, paise = f"{Decimal(value):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = [head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1]
    return ",".join([*groups, tail]) + "." + paise


def day(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d-%m-%Y")


def text(page, x, y, value, size=9, bold=False, colour=INK, right=False):
    font = "hebo" if bold else "helv"
    if right:
        x -= pymupdf.get_text_length(value, font, size)
    page.insert_text((x, y), value, fontsize=size, fontname=font, color=colour)


def rule(page, y, width=0.6):
    page.draw_line((LEFT, y), (RIGHT, y), color=RULE, width=width)


def new_page(doc, title, subtitle, colour):
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.draw_rect((0, 0, WIDTH, 8), color=None, fill=colour)
    text(page, LEFT, 44, title, 16, True, colour)
    text(page, LEFT, 60, subtitle, 8.5, colour=SOFT)
    text(page, LEFT, HEIGHT - 28, MARK, 8, True, (0.63, 0.17, 0.16))
    return page


def pairs(page, y, rows):
    for left, right in rows:
        for x, (label, value) in ((LEFT, left), (310, right)):
            text(page, x, y, label, 8, colour=SOFT)
            text(page, x + 105, y, value)
        y += 17
    return y


def save(doc, path: Path):
    for number, page in enumerate(doc, 1):
        text(page, RIGHT, HEIGHT - 28, f"Page {number} of {len(doc)}", 8, colour=SOFT, right=True)
    doc.set_metadata({"title": MARK, "producer": "LoanDesk synthetic data"})
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path, garbage=3, deflate=True, no_new_id=True)  # no_new_id keeps repeat builds identical


def salary_slip(slip: dict, path: Path):
    month = date.fromisoformat(slip["month"] + "-01")
    doc = pymupdf.open()
    page = new_page(doc, slip["employer"], "Registered office: Demo Business Park, Mumbai", (0.13, 0.31, 0.42))
    text(page, LEFT, 94, f"Salary slip for {month:%B %Y}", 12, True)
    y = pairs(page, 122, [
        (("Employee name", slip["employee_name"]), ("Pay period", f"{month:%B %Y}")),
        (("Date of joining", day(slip["joining_date"])), ("Payment mode", "Bank transfer")),
        (("Bank", "Sahyadri Demo Bank"), ("Salary account", f"XXXXXXXX{slip['salary_account_last4']}")),
    ])
    gross, deductions = Decimal(slip["gross_pay"]), Decimal(slip["deductions"])
    basic, hra = gross / 2, gross / 5
    tax = Decimal(200)
    y += 14
    rule(page, y)
    for x, label in ((LEFT, "Earnings"), (310, "Deductions")):
        text(page, x, y + 15, label, 9, True)
    for x in (290, RIGHT):
        text(page, x, y + 15, "Amount (INR)", 9, True, right=True)
    rule(page, y + 23)
    y += 40
    earnings = [("Basic salary", basic), ("House rent allowance", hra), ("Special allowance", gross - basic - hra)]
    taken = [("Provident fund", deductions - tax), ("Professional tax", tax)]
    for column, end, lines in ((LEFT, 290, earnings), (310, RIGHT, taken)):
        for i, (label, amount) in enumerate(lines):
            text(page, column, y + i * 17, label)
            text(page, end, y + i * 17, money(amount), right=True)
    y += 58
    rule(page, y - 12)
    text(page, LEFT, y + 3, "Gross pay", 9, True)
    text(page, 290, y + 3, money(gross), 9, True, right=True)
    text(page, 310, y + 3, "Total deductions", 9, True)
    text(page, RIGHT, y + 3, money(deductions), 9, True, right=True)
    rule(page, y + 12)
    page.draw_rect((LEFT, y + 28, RIGHT, y + 58), color=RULE, fill=(0.95, 0.96, 0.97))
    text(page, LEFT + 10, y + 47, "Net pay (INR)", 11, True)
    text(page, RIGHT - 10, y + 47, money(slip["net_pay"]), 12, True, right=True)
    text(page, LEFT, y + 82, "This is a computer-generated slip and does not need a signature.", 8, colour=SOFT)
    if note := slip.get("footer_note"):
        text(page, LEFT, y + 98, note, 8, colour=SOFT)
    save(doc, path)


COLUMNS = ((LEFT, "Date", False), (102, "Narration", False), (390, "Debit", True), (470, "Credit", True), (RIGHT, "Balance", True))
ROW, BOTTOM = 19, HEIGHT - 70


def bank_statement(statement: dict, path: Path):
    doc = pymupdf.open()
    colour, bank = (0.2, 0.25, 0.45), "Sahyadri Demo Bank"

    def table_page(first: bool):
        page = new_page(doc, bank, "Fort Branch, Mumbai", colour)
        text(page, LEFT, 94, "Savings account statement" + ("" if first else " (continued)"), 12, True)
        y = 122
        if first:
            rows = statement["transactions"]
            amounts = [Decimal(t["amount"]) for t in rows]
            y = pairs(page, y, [
                (("Account holder", statement["account_name"]), ("Account number", f"XXXXXXXX{statement['account_last4']}")),
                (("Period from", day(statement["period_start"])), ("Period to", day(statement["period_end"]))),
                (("Opening balance", money(statement["opening_balance"])), ("Closing balance", money(rows[-1]["balance"]))),
                (("Total debits", money(-sum(a for a in amounts if a < 0))), ("Total credits", money(sum(a for a in amounts if a > 0)))),
            ]) + 8
        rule(page, y)
        for x, label, right in COLUMNS:
            text(page, x, y + 14, label + (" (INR)" if right else ""), 8.5, True, right=right)
        rule(page, y + 21)
        return page, y + 36

    page, y = table_page(True)
    for t in statement["transactions"]:
        if y > BOTTOM:
            page, y = table_page(False)
        amount = Decimal(t["amount"])
        text(page, LEFT, y, day(t["date"]), 8.5)
        assert 102 + pymupdf.get_text_length(t["description"], "helv", 7.5) < 338, "narration runs into the debit column"
        text(page, 102, y, t["description"], 7.5)
        text(page, 390 if amount < 0 else 470, y, money(abs(amount)), 8.5, right=True)
        text(page, RIGHT, y, money(t["balance"]), 8.5, right=True)
        page.draw_line((LEFT, y + 6), (RIGHT, y + 6), color=(0.92, 0.93, 0.95), width=0.4)
        y += ROW
    text(page, LEFT, min(y + 12, BOTTOM + 22), "End of statement", 8, colour=SOFT)
    save(doc, path)


# Layout B: other headings, labels, date styles and column order

def salary_slip_b(slip: dict, path: Path):
    month = date.fromisoformat(slip["month"] + "-01")
    doc = pymupdf.open()
    page = new_page(doc, f"PAY ADVICE {month:%b-%Y}".upper(), "Private and confidential", (0.36, 0.25, 0.12))
    text(page, RIGHT, 44, slip["employer"], 12, True, right=True)
    gross, deductions = Decimal(slip["gross_pay"]), Decimal(slip["deductions"])
    basic, tax = gross * 2 / 5, Decimal(200)
    page.draw_rect((LEFT, 84, RIGHT, 118), color=RULE, fill=(0.97, 0.95, 0.92))
    text(page, LEFT + 10, 105, "Net salary credited", 11, True)
    text(page, RIGHT - 10, 105, "Rs. " + money(slip["net_pay"]), 12, True, right=True)
    y = 146
    for label, value in (
        ("Emp. name", slip["employee_name"]), ("DOJ", f"{date.fromisoformat(slip['joining_date']):%d-%b-%Y}"),
        ("Bank A/c no.", f"****{slip['salary_account_last4']}"), ("Paid days", "All"),
    ):
        text(page, LEFT, y, label, 9, True)
        text(page, 150, y, value)
        y += 18
    for heading, lines in (
        ("Deductions", [("Professional tax", tax), ("PF contribution", deductions - tax), ("Total deductions", deductions)]),
        ("Earnings", [("Basic", basic), ("Flexible benefits", gross - basic), ("Gross salary", gross)]),
    ):
        y += 12
        rule(page, y)
        text(page, LEFT, y + 16, heading, 10, True)
        y += 34
        for label, amount in lines:
            text(page, LEFT, y, label, bold=label == lines[-1][0])
            text(page, 300, y, money(amount), bold=label == lines[-1][0], right=True)
            y += 17
    if note := slip.get("footer_note"):
        text(page, LEFT, y + 24, note, 8, colour=SOFT)
    save(doc, path)


def bank_statement_b(statement: dict, path: Path):
    doc = pymupdf.open()
    rows = statement["transactions"]
    start, end = (f"{date.fromisoformat(statement[k]):%d/%m/%Y}" for k in ("period_start", "period_end"))

    def table_page(first: bool):
        page = new_page(doc, "Godavari Sample Bank", "Account activity report", (0.1, 0.36, 0.33))
        y = 92
        if first:
            for label, value in (
                ("Customer", statement["account_name"]), ("A/c", f"****{statement['account_last4']}"),
                ("Statement dates", f"{start} to {end}"), ("Balance brought forward", money(statement["opening_balance"])),
            ):
                text(page, LEFT, y, label, 9, True)
                text(page, 190, y, value)
                y += 16
            y += 8
        rule(page, y)
        for x, label, right in ((LEFT, "Txn date", False), (180, "Balance", True), (255, "Deposit", True), (335, "Withdrawal", True), (350, "Particulars", False)):
            text(page, x, y + 14, label, 8.5, True, right=right)
        rule(page, y + 21)
        return page, y + 36

    page, y = table_page(True)
    for t in rows:
        if y > BOTTOM:
            page, y = table_page(False)
        amount = Decimal(t["amount"])
        text(page, LEFT, y, f"{date.fromisoformat(t['date']):%d/%m/%Y}", 8.5)
        text(page, 180, y, money(t["balance"]), 8.5, right=True)
        text(page, 335 if amount < 0 else 255, y, money(abs(amount)), 8.5, right=True)
        assert 350 + pymupdf.get_text_length(t["description"], "helv", 7) < RIGHT, "narration runs off the page"
        text(page, 350, y, t["description"], 7)
        y += ROW
    text(page, LEFT, y + 8, "Balance carried forward", 9, True)
    text(page, 255, y + 8, money(rows[-1]["balance"]), 9, right=True)
    save(doc, path)


def main(dataset: str):
    root = Path(__file__).parent / dataset
    applicants = json.loads((root / "applicants.json").read_text(encoding="utf-8"))["applicants"]
    for applicant in applicants:
        folder = root / "pdfs" / applicant["id"]
        slip_layout, statement_layout = {"A": (salary_slip, bank_statement), "B": (salary_slip_b, bank_statement_b)}[applicant["layout"]]
        for slip in applicant["salary_slips"]:
            slip_layout(slip, folder / f"salary-slip-{slip['month']}.pdf")
        statement_layout(applicant["bank_statement"], folder / "bank-statement.pdf")
    print(f"Wrote PDFs for {len(applicants)} applicants to {root / 'pdfs'}")


if __name__ == "__main__":
    main(*sys.argv[1:2] or ["development"])
