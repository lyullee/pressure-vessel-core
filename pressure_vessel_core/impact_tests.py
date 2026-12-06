"""Evaluate three Charpy results against supplied acceptance criteria."""

from decimal import Decimal, ROUND_HALF_UP
from math import isclose
from .u1 import _flag, _number, _one_of
from .u3 import _text
from .ug23 import _positive
from .ug43 import _Checks


def _metric(units):
    system = _one_of(units, ("SI", "US"), "units")
    if system is None:
        raise ValueError("Units are required")
    return system == "SI"


def _less(value, limit):
    return value < limit and not isclose(value, limit, rel_tol=1e-15)


def _specimen_values(values, name):
    if values is None:
        return None
    if not isinstance(values, list) or len(values) != 3:
        raise ValueError(f"{name} must contain three specimens")
    results = [_number(value, name) for value in values]
    return None if None in results else results


def _override(checks, satisfied, **fields):
    result = checks.result(**fields)
    if result["status"] == "SATISFIES_CHECKED_REQUIREMENTS":
        result["status"] = satisfied
    return result


def acceptance(*, units, initial_values, required_average=None, required_single=None, criteria_evidence=None,
               round_initial_average=False, erratic_result_evidence=None, retest_values=None,
               high_energy_option=False, reported_lateral_expansion=None, retest_full_size=None,
               full_size_retest_required_average=None):
    """Check three Charpy specimen results and applicable retests."""
    si = _metric(units)
    tested = _specimen_values(initial_values, "initial test values")
    retest = _specimen_values(retest_values, "retest values")
    checks = _Checks()
    if tested is None:
        checks.missing.append("initial_values")
        return checks.result(reference="UG-84(c)(6)")
    if _flag(high_energy_option):
        if _specimen_values(reported_lateral_expansion, "lateral expansion") is None:
            checks.missing.append("lateral_expansion_reporting")
        cutoff = 100 if si else 75
        if all(not _less(value, cutoff) for value in tested):
            return _override(checks, "ACCEPTED", reference="UG-84(c)(2)(-a)")
        if retest is None:
            return _override(checks, "FULL_SIZE_RETEST_PERMITTED", reference="UG-84(c)(6)")
        checks.check("retest_full_size", _flag(retest_full_size))
        checks.cite("criteria_evidence", criteria_evidence)
        criterion = _positive(full_size_retest_required_average, "required full-size retest average")
        if criterion is None:
            checks.missing.append("full_size_retest_required_average")
        success = criterion is not None and all(not _less(value, criterion) for value in retest)
        return _override(checks, "ACCEPTED_AFTER_RETEST" if success else "REJECTED", reference="UG-84(c)(6)")

    required = _positive(required_average, "required average value")
    individual = _positive(required_single, "minimum individual value")
    checks.cite("criteria_evidence", criteria_evidence)
    if None in (required, individual):
        checks.missing.append("required_average_and_single")
        return checks.result(reference="UG-84(c)(6)")
    if individual > required:
        raise ValueError("Minimum individual value cannot exceed the required average")
    raw = sum(Decimal(str(value)) for value in tested) / 3
    mean = float(raw.quantize(Decimal("1"), rounding=ROUND_HALF_UP) if _flag(round_initial_average) else raw)
    below_average = sum(_less(value, required) for value in tested)
    below_single = sum(_less(value, individual) for value in tested)
    erratic = _text(erratic_result_evidence, "defective specimen or uncertain test procedure")
    mandated = (not _less(mean, individual) and below_average > 1) or below_single == 1
    if not _less(mean, required) and below_average <= 1 and below_single == 0 and not erratic:
        disposition = "ACCEPTED"
    elif not (mandated or erratic):
        disposition = "REJECTED"
    elif retest is None:
        disposition = "RETEST_REQUIRED" if mandated else "RETEST_PERMITTED"
    else:
        disposition = "ACCEPTED_AFTER_RETEST" if all(not _less(value, required) for value in retest) else "REJECTED"
    return _override(checks, disposition, initial_average=mean, below_required_average=below_average,
                     below_individual_minimum=below_single, reference="UG-84(c)(6)")
