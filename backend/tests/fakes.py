"""Stands in for a model that reads the synthetic layout correctly. It shows the pipeline works, not how well a real model reads."""

import json
import re

from conftest import label

from app.llm import LLMError
from app.notes import NoteAnswer
from app.extraction import SlipPage, StatementPage

MONEY = r"-?[\d,]+\.\d\d"


def quoted(text, pattern, convert=lambda v: v):
    m = re.search(pattern, text)
    return m and {"value": convert(m[1].strip()), "quote": m[0]}


def iso(value):
    return "-".join(reversed(value.split("-")))


def plain(value):
    return value.replace(",", "")


class FakeLLM:
    name, model, last = "fake", "fake-1", None

    def __init__(self, edit=None, fail=()):
        """edit changes an answer before it is returned. fail lists the schemas that raise an error."""
        self.edit, self.fail, self.calls = edit, fail, []

    def complete(self, system, content, schema):
        self.calls.append((system, content, schema))
        if schema in self.fail:
            raise LLMError("The model could not be reached.")
        answer = {SlipPage: self.slip, StatementPage: self.statement, NoteAnswer: self.note}[schema](content)
        if self.edit:
            self.edit(schema, answer)
        return schema.model_validate(answer)

    def slip(self, text):
        return {
            "month": quoted(text, r"Salary slip for (\w+ \d{4})"),
            "employee_name": quoted(text, r"Employee name +(.+?)(?=  )"),
            "employer": quoted(text, r"(?<=\n) *(\S.*?)(?=\n)"),
            "joining_date": quoted(text, r"Date of joining +(\S+)", iso),
            "salary_account_last4": quoted(text, r"Salary account +X+(\d{4})"),
            "net_pay": quoted(text, rf"Net pay \(INR\) +({MONEY})", plain),
        }

    def statement(self, text):
        rows, balance = [], None
        opening = quoted(text, rf"Opening balance +({MONEY})", plain)
        if opening:
            balance = float(opening["value"])
        for m in re.finditer(rf"^ *(\d\d-\d\d-\d{{4}}) +(.+?) +({MONEY}) +({MONEY})$", text, re.M):
            after = float(plain(m[4]))
            kind = label({"description": " ".join(m[2].split())})
            rows.append({
                "quote": m[0], "date": iso(m[1]), "amount": plain(m[3]), "balance": plain(m[4]),
                "direction": "credit" if after > balance else "debit", "kind": kind["kind"], "party": kind.get("party"),
            })
            balance = after
        return {
            "account_name": quoted(text, r"Account holder +(.+?)(?=  )"),
            "account_last4": quoted(text, r"Account number +X+(\d{4})"),
            "period_start": quoted(text, r"Period from +(\S+)", iso),
            "period_end": quoted(text, r"Period to +(\S+)", iso),
            "opening_balance": opening,
            "closing_balance": quoted(text, rf"Closing balance +({MONEY})", plain),
            "transactions": rows,
        }

    def note(self, content):
        results = json.loads(content)
        word = {"APPROVE": "approval", "REFER": "referral", "REJECT": "rejection"}[results["recommendation"]]
        rules = ", ".join(r["id"] for r in results["rules"] if r["result"] != "PASS")
        return {
            "recommendation": results["recommendation"],
            "explanation": f"The results support {word}. Rules to review: {rules or 'none'}.",
        }
