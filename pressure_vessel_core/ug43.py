"""Collect rule findings and missing evidence."""

from .u3 import _text


class _Checks:
    def __init__(self):
        self.issues = []
        self.missing = []

    def check(self, field, fact):
        if fact is None:
            self.missing.append(field)
        elif not fact:
            self.issues.append(field)

    def cite(self, field, evidence):
        if _text(evidence, field) is None:
            self.missing.append(field)

    def within(self, field, value, minimum=None, maximum=None):
        if value is None or minimum is None and maximum is None:
            self.missing.append(field)
        else:
            self.check(field, (minimum is None or value >= minimum) and (maximum is None or value <= maximum))

    def result(self, **fields):
        status = "DOES_NOT_SATISFY" if self.issues else "HOLD" if self.missing else "SATISFIES_CHECKED_REQUIREMENTS"
        return {"status": status, "issues": self.issues, "missing": self.missing, **fields}
