"""UG-23 stress selection, axial buckling and stress-category limits."""
from .u1 import _all, _exact, _flag, _negate, _number, _one_of
from .u3 import _text

TENSION = {
    "UCS": ("Section II-D/1A",), "UNF": ("Section II-D/1B",),
    "UHA": ("Section II-D/1A", "Section II-D/1B"), "UCI": ("UCI-23",),
    "UCD": ("UCD-23",), "UHT": ("Section II-D/1A",), "ULT": ("ULT-23",),
}


def _required_units(units):
    if _one_of(units, ("SI", "US"), "construction units") is None:
        raise ValueError("Construction units are required")


def _positive(value, name):
    value = _number(value, name)
    if value is not None and value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _temperature(value):
    return _number(value, "temperature", minimum=None)


def _interp(pairs, value):
    for i, (x, y) in enumerate(pairs):
        if x == value:
            return y
        if x > value:
            if i == 0:
                break
            left, lower = pairs[i-1]
            return lower + (y-lower)*(value-left)/(x-left)
    return None


def _pairs(values):
    if not isinstance(values, list) or not values:
        raise ValueError("Supply a nonempty certified axis")
    if any(not isinstance(pair, (list, tuple)) or len(pair) != 2 or None in pair for pair in values):
        raise ValueError("Supply axis/value pairs")
    keys = [key for key, _ in values]
    if any(a >= b for a, b in zip(keys, keys[1:])):
        raise ValueError("Rows must be in strictly ascending axis order")
    return values


def tensile_limit(*, units, temperature, material):
    """Use an explicitly selected qualified specification and grade at coincident temperature."""
    _required_units(units)
    t = _temperature(temperature)
    fields = {"specification", "grade", "part", "bolting", "unit_system", "values", "data_table",
              "table_reference", "all_grade_limits_evidence"}
    if not isinstance(material, dict) or set(material) - fields:
        raise ValueError("Malformed material selection")
    part = _one_of(material.get("part"), TENSION, "material part")
    bolt = _flag(material.get("bolting"))
    data_units = _one_of(material.get("unit_system"), ("SI", "US"), "table unit system")
    chosen_table = _text(material.get("data_table"), "table identity")
    specification = _text(material.get("specification"), "material specification")
    grade = _text(material.get("grade"), "selected grade")
    source = _text(material.get("table_reference"), "table provenance")
    grade_evidence = _text(material.get("all_grade_limits_evidence"), "grade requirement evidence")
    applicable = TENSION.get(part, ())
    if part in ("UCS", "UNF", "UHA"):
        applicable = ("Section II-D/3",) if bolt is True else applicable if bolt is False else ()
    missing = []
    for key, val in (("temperature", t), ("part", part), ("specification", specification),
                     ("grade", grade), ("table_reference", source), ("grade_requirements_and_limits", grade_evidence)):
        if val is None:
            missing.append(key)
    if data_units != units:
        missing.append("matching_table_units")
    if chosen_table not in applicable:
        missing.append("applicable_table_selection")
    rows = material.get("values")
    if rows is None:
        missing.append("table_values")
        allowable = None
    else:
        if not isinstance(rows, list) or any(
                not isinstance(row, dict) or set(row) != {"temperature", "stress"} for row in rows):
            raise ValueError("Malformed stress table rows")
        pairs = _pairs([(_temperature(row["temperature"]), _positive(row["stress"], "allowable stress"))
                        for row in rows])
        allowable = None if t is None else _interp(pairs, t)
        if allowable is None and t is not None:
            missing.append("covered_temperature_range")
    return {"status": "HOLD" if missing else "CALCULATED", "missing": missing,
            "allowable_tensile_stress": None if missing else allowable,
            "required_table": applicable[0] if len(applicable) == 1 else chosen_table,
            "table_options": list(applicable), "table_reference": source, "grade_evidence": grade_evidence}


def _compression_line(points, factor_a, modulus):
    if factor_a < points[0][0]:
        return None if modulus is None else factor_a*modulus/2
    if factor_a >= points[-1][0]:
        return points[-1][1]
    return _interp(points, factor_a)


def compression_limit(*, units, temperature, outside_radius, thickness, allowable_tensile_stress=None,
                      shell_construction, applied_longitudinal_stress=None, data_source=None,
                      reference=None, curves=None):
    _required_units(units)
    t = _positive(thickness, "shell thickness")
    radius = _positive(outside_radius, "outside radius")
    if radius is None or t is None or radius <= t:
        raise ValueError("Require 0 < thickness < outside radius")
    temperature = _temperature(temperature)
    s = _positive(allowable_tensile_stress, "allowable tension")
    applied = _number(applied_longitudinal_stress, "applied longitudinal compression")
    _one_of(shell_construction, ("seamless", "butt_welded"), "shell construction")
    _one_of(data_source, ("chart", "tabular"), "compression data source")
    _text(reference, "chart or table reference")
    factor_a = .125*t/radius
    missing = [key for key, value in (("temperature", temperature), ("chart_or_table_provenance", reference),
               ("shell_construction", shell_construction), ("data_source", data_source),
               ("allowable_tensile_stress", s), ("chart_or_table_curves", curves)) if value is None]
    responses = []
    if curves is not None:
        if not isinstance(curves, list) or not curves:
            raise ValueError("Provide the cited material's chart lines")
        for line in curves:
            if not isinstance(line, dict) or set(line) - {"temperature", "modulus", "points"}:
                raise ValueError("Malformed chart curve")
            axis = _temperature(line.get("temperature"))
            modulus = _positive(line.get("modulus"), "chart modulus")
            points = _pairs(line.get("points"))
            for a, b in points:
                _positive(a, "chart A")
                _positive(b, "chart B")
            responses.append((axis, _compression_line(points, factor_a, modulus)))
        temperatures = _pairs([(axis, 0) for axis, _ in responses])
        if temperature is not None:
            if not temperatures[0][0] <= temperature <= temperatures[-1][0]:
                missing.append("covered_temperature_range")
            else:
                for i, (axis, value) in enumerate(responses):
                    if axis == temperature:
                        factor_b = value
                        break
                    if axis > temperature:
                        previous = responses[i-1]
                        factor_b = None if value is None or previous[1] is None else _interp(
                            [previous, (axis, value)], temperature)
                        break
                if factor_b is None:
                    missing.append("elastic_branch_modulus")
    if missing:
        return {"status": "HOLD", "missing": missing, "factor_a": factor_a,
                "factor_b": None, "allowable_compressive_stress": None, "efficiency": 1}
    limit = min(s, factor_b)
    action = ("APPLIED_STRESS_NEEDED" if applied is None else "INCREASE_THICKNESS_AND_REPEAT"
              if applied > factor_b else "REVIEW_LOAD_OR_DESIGN" if applied > limit
              else "WITHIN_COMPRESSIVE_LIMIT")
    return {"status": "CALCULATED", "missing": [], "factor_a": factor_a, "factor_b": factor_b,
            "allowable_compressive_stress": limit, "efficiency": 1, "action": action,
            "source_reference": reference}


def primary_limits(*, tensile_allowable, membrane_stress, combined_primary_membrane_and_bending,
                   loading_basis_evidence=None, special_bending_limit_applies=None,
                   special_bending_limit=None, special_bending_reference=None,
                   wind_or_earthquake=None, stress_source=None, membrane_base_allowable=None):
    s = _positive(tensile_allowable, "allowable stress")
    membrane = _number(membrane_stress, "general membrane stress")
    combined = _number(combined_primary_membrane_and_bending, "primary membrane plus bending")
    special = _flag(special_bending_limit_applies)
    _one_of(wind_or_earthquake, ("wind", "earthquake", "simultaneous"), "load combination")
    allowable_sources = ("internal_pressure", "external_pressure", "axial_cylinder_compression")
    _one_of(stress_source, (*allowable_sources, "other"), "stress source")
    base = _positive(membrane_base_allowable, "applicable membrane base limit")
    bending = _positive(special_bending_limit, "special bending limit")
    _text(special_bending_reference, "special bending limit source")
    _text(loading_basis_evidence, "loading and stress basis")
    applies = wind_or_earthquake in ("wind", "earthquake") and stress_source in allowable_sources
    membrane_limit = None if s is None or applies and base is None else (
        _exact(base)*_exact(1.2) if applies else _exact(base if base is not None else s))
    bending_limit = (_exact(bending) if special and bending and special_bending_reference else
                     _exact(s)*_exact(1.5) if special is False and s is not None else None)
    if (membrane_limit is not None and membrane is not None and _exact(membrane) > membrane_limit
            or bending_limit is not None and combined is not None and _exact(combined) > bending_limit):
        status = "LIMIT_EXCEEDED"
    elif (None in (membrane_limit, bending_limit, membrane, combined) or not loading_basis_evidence
          or wind_or_earthquake is not None and stress_source is None):
        status = "HOLD"
    else:
        status = "WITHIN_PRIMARY_LIMITS"
    return {"status": status, "membrane_limit": None if membrane_limit is None else float(membrane_limit),
            "bending_combined_limit": None if bending_limit is None else float(bending_limit),
            "enhancement_applied": applies, "loading_basis_evidence": loading_basis_evidence}


def discontinuity_limit(*, method, allowable_stress, computed_primary_plus_secondary,
                        discontinuity_source=None, yield_at_temperature=None,
                        allowable_time_dependent=None, room_min_yield=None, room_min_tensile=None,
                        yield_reference=None):
    if _one_of(method, ("3S", "2SY"), "stress limit expression") is None:
        raise ValueError("A limit expression is required")
    s = _positive(allowable_stress, "allowable stress")
    actual = _number(computed_primary_plus_secondary, "primary plus secondary stress")
    source = _one_of(discontinuity_source, ("1-5(g)", "1-8(e)", "UHX", "5"), "discontinuity provision")
    ys = _positive(yield_at_temperature, "yield strength at temperature")
    y = _positive(room_min_yield, "specified room-temperature minimum yield")
    tensile = _positive(room_min_tensile, "specified room-temperature minimum tensile")
    _text(yield_reference, "Table Y-1 evidence")
    non_time = _negate(_flag(allowable_time_dependent))
    ratio = None if y is None or tensile is None else _exact(y)/_exact(tensile)
    permitted = _all(non_time, None if ratio is None else ratio <= _exact(.7))
    if method == "2SY" and permitted is False:
        return {"status": "ALTERNATE_NOT_PERMITTED", "limit": None}
    if method == "2SY" and (permitted is None or not yield_reference or ys is None):
        return {"status": "HOLD", "limit": None}
    base = ys if method == "2SY" else s
    if base is None or actual is None or source is None:
        return {"status": "HOLD", "limit": None}
    limit = _exact(base)*(2 if method == "2SY" else 3)
    return {"status": "WITHIN_DISCONTINUITY_LIMIT" if _exact(actual) <= limit else "LIMIT_EXCEEDED",
            "limit": float(limit), "reference": source, "yield_reference": yield_reference}
