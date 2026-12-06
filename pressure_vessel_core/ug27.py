"""UG-27 formula evaluation; does not establish vessel compliance.

P and S use MPa; R and returned t use mm. E is supplied separately
for each joint direction. Inputs must already represent the applicable
design condition. No material lookup, corrosion or mill tolerance is inferred.
"""
from ._contract import json_data
from .ug27_shell import _branch

RULES = {
    "ug27.c1": ("hoop", 92),
    "ug27.c2": ("axial", 93),
    "ug27.d": ("sphere", 93),
}


def calculate(selector, *, pressure_mpa, radius_mm, stress_mpa, efficiency,
              edition="2017", units="MPa-mm"):
    """Return pressure-only required thickness or HOLD beyond formula limits.

    Use the shell route's shared checks for the published limits. Report the
    applicable alternate route when this formula needs further review.
    """
    if selector not in RULES:
        raise ValueError(f"Unknown selector: {selector}")
    if edition != "2017" or units != "MPa-mm":
        raise ValueError("Only edition 2017 and MPa-mm are supported")
    values = (pressure_mpa, radius_mm, stress_mpa, efficiency)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        raise TypeError("Inputs must be real int or float values")
    for value in values:
        json_data(value)
    if pressure_mpa < 0 or radius_mm <= 0 or stress_mpa <= 0 or not 0 < efficiency <= 1:
        raise ValueError("Require P >= 0, R > 0, S > 0, 0 < E <= 1")
    name, page = RULES[selector]
    branch = _branch(name, radius_mm, stress_mpa, efficiency, pressure_mpa, None, "SI", False)
    clause = branch["equation"]
    pending = ["UG-16 minimum thickness and design dimensions", "UG-22 other loads",
               "UG-23/24 allowable stress", "UW-12/UG-53 efficiency",
               "UG-25 corrosion and manufacturing allowances",
               "UG-27(e)-(g) and other applicable construction requirements"]
    if selector == "ug27.c2":
        pending.append("Endnote 20 governing conditions; combine with c1 using separate E")
    alternate = {}
    if "alternate_equation" in branch:
        alternate = {"alternate_selector": "ug27.shell", "alternate_equation": branch["alternate_equation"]}
        pending.append("Use ug27.shell to evaluate Appendix 1 applicability or review overlapping limits")
    return {"selector": selector, "edition": edition, "units": units,
            "formula_status": branch["formula_status"], "reason": branch["reason"],
            "engineering_status": "HOLD", "required_thickness_mm": branch["required_thickness"],
            "source": {"clause": clause, "pdf_page": page,
                       "printed_page": page - 74, "endnotes_pdf_page": 770,
                       "clauses": [clause], "pdf_pages": [page]},
            "applicability": {key: branch[key] for key in (
                "thickness_within_general_limit", "pressure_within_general_limit")},
            "pending_checks": pending, **alternate}


def dispatch(selector, inputs):
    """Public JSON-compatible wrapper; unknown or extra inputs are rejected."""
    if not isinstance(inputs, dict):
        raise TypeError("inputs must be a mapping")
    return calculate(selector, **inputs)
