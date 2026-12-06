"""UG-28 trial external-pressure checks and qualified support geometry."""
from math import isclose

from .u1 import _flag, _number, _one_of
from .u3 import _text
from .ug23 import _interp, _pairs, _positive, _required_units

SUPPORTS = {
    "formed_head": None, "stiffening_ring": "UG-29", "jacket_closure": "9-5",
    "cone_junction": "1-8", "toriconical_knuckle_junction": "1-8", "tube_sheet": None,
}
SMALL_PRESSURE = {"SI": .103, "US": 15}


def _support(endpoint, side):
    if not isinstance(endpoint, dict) or set(endpoint) - {"type", "position", "head_depth", "qualification"}:
        raise ValueError("Malformed support datum")
    kind = _one_of(endpoint.get("type"), SUPPORTS, "support type")
    position = _number(endpoint.get("position"), "support coordinate", minimum=None)
    depth = _positive(endpoint.get("head_depth"), "formed head depth")
    witness = _text(endpoint.get("qualification"), "support qualification")
    if kind is None or position is None or kind == "formed_head" and depth is None:
        return None
    if SUPPORTS[kind] and not witness:
        return None
    effective = position+side*depth/3 if kind == "formed_head" else position
    return {"effective_position": effective, "type": kind, "governing_reference": SUPPORTS[kind],
            "qualification": witness}


def design_length(*, left, right):
    """Add one-third of each applicable nonconical head depth to the tangent span."""
    first = _support(left, -1)
    last = _support(right, 1)
    if first is None or last is None:
        return {"status": "HOLD", "design_length": None, "supports": [first, last]}
    if (first["type"] == "tube_sheet") != (last["type"] == "tube_sheet"):
        raise ValueError("Supply both tube sheets for a tube clear span")
    distance = last["effective_position"] - first["effective_position"]
    if distance <= 0:
        raise ValueError("The right qualified support must follow the left support")
    return {"status": "CALCULATED", "design_length": distance, "supports": [first, last]}


def transition_support(*, acts_as_support=None, has_knuckle=None, adjacent_required_thicknesses=None,
                       transition_thickness=None, reinforcement_evidence=None,
                       moment_of_inertia_evidence=None):
    acts = _flag(acts_as_support)
    knuckle = _flag(has_knuckle)
    inertia = _text(moment_of_inertia_evidence, "junction moment of inertia")
    reinforcement = _text(reinforcement_evidence, "1-8 reinforcement")
    refs = ["1-8", "UG-33(f)", "Figure UG-28.1 Notes (1)–(3)"]
    if acts is True:
        return {"status": "EVIDENCED_SUPPORT" if inertia else "HOLD", "references": refs}
    if adjacent_required_thicknesses is None:
        required = None
    else:
        if not isinstance(adjacent_required_thicknesses, list) or not adjacent_required_thicknesses:
            raise ValueError("Supply each adjacent cylindrical section's required thickness")
        values = [_positive(value, "required adjacent thickness") for value in adjacent_required_thicknesses]
        required = None if None in values else max(values)
    trial = _positive(transition_thickness, "transition thickness")
    if required is not None and trial is not None and trial < required:
        status = "DOES_NOT_SATISFY"
    elif acts is None or knuckle is None or required is None or trial is None or not knuckle and not reinforcement:
        status = "HOLD"
    else:
        status = "SATISFIES_INPUT_CHECKS"
    return {"status": status, "minimum_transition_thickness": required,
            "evaluate_adjacent_sections_separately": True, "references": refs}


def _material_data(curves, temperature, a, mode):
    data = []
    for curve in curves:
        if not isinstance(curve, dict) or set(curve) - {"temperature", "modulus", "points"}:
            raise ValueError("Malformed material curve")
        axis = _number(curve.get("temperature"), "curve temperature", minimum=None)
        points = _pairs(curve.get("points"))
        for factor_a, factor_b in points:
            _positive(factor_a, "curve A")
            _positive(factor_b, "curve B")
        if axis is None:
            raise ValueError("Each curve requires a temperature")
        modulus = _positive(curve.get("modulus"), "modulus")
        # Left of the material chart is the analytic elastic branch. A table may
        # cover it with listed B, but does not authorize a missing table extrapolation.
        if a < points[0][0]:
            regime = "elastic" if mode == "chart" else "table_left"
            b = a*modulus/2 if mode == "chart" and modulus is not None else None
        elif a >= points[-1][0]:
            regime = "right_termination"
            b = points[-1][1]
        else:
            regime = "curve"
            b = _interp(points, a)
        data.append((axis, b, points[-1][1]*2, regime, modulus))
    _pairs([(axis, 0) for axis, *_ in data])
    for index, entry in enumerate(data):
        axis, b, yield_strength, regime, modulus = entry
        if axis == temperature:
            return b, yield_strength, [regime], modulus
        if index and axis > temperature:
            previous_axis, lower_b, lower_y, lower_regime, lower_e = data[index-1]
            if previous_axis < temperature:
                b_current = None if lower_b is None or b is None else _interp(
                    [(previous_axis, lower_b), (axis, b)], temperature)
                e_current = None if lower_e is None or modulus is None else _interp(
                    [(previous_axis, lower_e), (axis, modulus)], temperature)
                return (b_current, _interp([(previous_axis, lower_y), (axis, yield_strength)], temperature),
                        [lower_regime, regime], e_current)
    return None, None, [], None


def _read_figure_g(reading, ratio, length_ratio):
    if reading is None:
        return None, "FIGURE_G_READING_NEEDED"
    fields = {"a", "diameter_thickness_ratio", "chart_length_ratio", "reference"}
    if not isinstance(reading, dict) or set(reading) - fields:
        raise ValueError("Malformed Figure G reading")
    x = _positive(reading.get("diameter_thickness_ratio"), "Figure G ratio")
    y = _positive(reading.get("chart_length_ratio"), "Figure G length ratio")
    a = _positive(reading.get("a"), "Figure G A")
    source = _text(reading.get("reference"), "Figure G evidence")
    if None in (x, y, a, source):
        return None, "FIGURE_G_READING_NEEDED"
    if not (isclose(x, ratio, rel_tol=1e-12) and isclose(y, length_ratio, rel_tol=1e-12)):
        return None, "FIGURE_G_READING_MISMATCH"
    return a, None


def _chart_basis(units, basis, design_material, reference):
    identity_fields = ("specification", "grade")
    if design_material is not None:
        if not isinstance(design_material, dict) or set(design_material) != set(identity_fields):
            raise ValueError("Design material requires specification and grade")
        expected = tuple(_text(design_material[field], f"design material {field}") for field in identity_fields)
        if None in expected:
            raise ValueError("Design material requires specification and grade")
    if basis is None:
        return None, "MATERIAL_BASIS_REQUIRED"
    fields = (*identity_fields, "units", "edition", "reference")
    if not isinstance(basis, dict) or set(basis) - set(fields):
        raise ValueError("Malformed external-pressure material basis")
    actual = {field: _text(basis.get(field), f"chart {field}") for field in fields}
    if None in actual.values():
        return None, "MATERIAL_BASIS_REQUIRED"
    if actual["units"] != units:
        return None, "MATERIAL_UNITS_MISMATCH"
    if actual["edition"] != "2017":
        return None, "MATERIAL_EDITION_MISMATCH"
    if reference is not None and actual["reference"].strip() != reference.strip():
        return None, "MATERIAL_REFERENCE_MISMATCH"
    if design_material is not None:
        chart_identity = tuple(actual[field] for field in identity_fields)
        if any(left.strip().casefold() != right.strip().casefold() for left, right in zip(expected, chart_identity)):
            return None, "MATERIAL_IDENTITY_MISMATCH"
    return actual, None


def trial_pressure(*, units, shape, outside_size, thickness, design_pressure, design_temperature,
                   max_expected_external_difference=None, joint=None, lap_joint=None,
                   design_length=None, geometry_reading=None, material_reference=None,
                   material_data_source=None, material_curves=None, tensile_allowable=None,
                   material_basis=None, design_material=None):
    """Evaluate one trial thickness. outside_size is Do for cylinders, Ro for spheres."""
    _required_units(units)
    if _one_of(shape, ("cylinder", "tube", "sphere"), "shape") is None:
        raise ValueError("A supported shell or tube geometry is required")
    _one_of(joint, ("seamless", "butt_welded", "lap", "other"), "shell construction")
    _one_of(material_data_source, ("chart", "tabular"), "material source")
    lap = _flag(lap_joint)
    source = _text(material_reference, "Section II-D material source")
    d = _positive(outside_size, "outside diameter or radius")
    t = _positive(thickness, "trial thickness")
    length = _positive(design_length, "design length")
    if d is None or t is None or d/t <= (1 if shape == "sphere" else 2):
        raise ValueError("The metal must leave a positive inside diameter or radius")
    temperature = _number(design_temperature, "design temperature", minimum=None)
    p = _number(design_pressure, "design pressure")
    expected = _number(max_expected_external_difference, "maximum expected differential pressure")
    s_tension = _positive(tensile_allowable, "allowable tension")
    x = d/t
    branch = "SPHERICAL_SHELL" if shape == "sphere" else "CYLINDER_DO_T_GE_10" if x >= 10 else "CYLINDER_DO_T_LT_10"
    base = {"status": "HOLD", "branch": branch, "diameter_or_radius_over_thickness": x,
            "allowable_external_pressure": None, "material_reference": source, "engineering_status": "HOLD"}
    if joint == "other" or lap is not None and (joint == "lap") != lap:
        return {**base, "reason": "JOINT_CONFIGURATION_REVIEW_NEEDED"}
    if None in (joint, lap, p, expected, temperature):
        return {**base, "reason": "DESIGN_INPUTS_NEEDED"}
    if None in (material_curves, material_data_source):
        return {**base, "reason": "EXTERNAL_MATERIAL_DATA_NEEDED"}
    basis, basis_issue = _chart_basis(units, material_basis, design_material, source)
    if basis_issue:
        return {**base, "reason": basis_issue}
    base.update(material_reference=basis["reference"], material_basis=basis)
    if not isinstance(material_curves, list) or not material_curves:
        raise ValueError("Provide the applicable recorded material curves")
    length_ratio = None
    if shape == "sphere":
        a = .125/x
    else:
        if length is None:
            return {**base, "reason": "DESIGN_LENGTH_NEEDED"}
        length_ratio = min(50., max(.05, length/d))
        if x < 4:
            a = min(.1, 1.1/x**2)
        else:
            a, missing = _read_figure_g(geometry_reading, x, length_ratio)
            if missing:
                return {**base, "reason": missing, "chart_length_ratio": length_ratio}
    b, yield_strength, regimes, modulus = _material_data(material_curves, temperature, a, material_data_source)
    factors = {"chart_length_ratio": length_ratio, "factor_a": a, "factor_b": b, "material_curve_paths": regimes}
    if b is None:
        reason = ("TEMPERATURE_NOT_COVERED" if not regimes else
                  "TABULAR_A_BELOW_MINIMUM" if "table_left" in regimes else "MODULUS_REQUIRED")
        return {**base, **factors, "reason": reason}
    a1 = a2 = None
    if branch == "SPHERICAL_SHELL":
        pa = .0625*modulus/x**2 if regimes == ["elastic"] else b/x
    elif branch == "CYLINDER_DO_T_GE_10":
        pa = 2*a*modulus/(3*x) if regimes == ["elastic"] else 4*b/(3*x)
    else:
        if s_tension is None:
            return {**base, **factors, "reason": "UG-23_TENSILE_ALLOWABLE_NEEDED"}
        s = min(2*s_tension, .9*yield_strength)
        a1 = (2.167/x-.0833)*b
        a2 = 2*s/x*(1-1/x)
        pa = min(a1, a2)
    demand = max(p, expected)*(2 if lap else 1)
    status = ("PRESSURE_CAPACITY_SUFFICIENT"
              if pa >= demand else "INCREASE_THICKNESS_AND_REPEAT")
    return {**base, **factors, "status": status, "reason": None, "allowable_external_pressure": pa,
            "design_pressure_covers_operating": p >= expected, "geometry_reference": geometry_reading,
            "effective_pressure_demand": demand, "pressure_a1": a1, "pressure_a2": a2}


def use_route(*, shape, other_external_loads=None, circumferential_joints_present=None):
    shapes = ("cylinder", "tube", "sphere", "partial_cylinder_jacket", "noncircular_collapsing_chamber",
              "formed_head")
    if _one_of(shape, shapes, "shape") is None:
        raise ValueError("A shape is required")
    other = _flag(other_external_loads)
    joints = _flag(circumferential_joints_present)
    special = shape in ("partial_cylinder_jacket", "noncircular_collapsing_chamber")
    route = "STAYBOLT_OR_PROOF_TEST" if special else "UG-33" if shape == "formed_head" else "UG-28"
    return {"external_route": route, "additional_support_review": other,
            "circumferential_joint_load_review": ("REQUIRED" if joints else "HOLD" if joints is None
                                                 else "NOT_APPLICABLE"),
            "references": ["UG-47–UG-50", "UG-101(p)", "UG-22"] if special else ["UG-22", route]}


def external_marking(*, units, design_pressure, user_required_maewp=None, design_maewp=None,
                     marked_maewp=None, user_evidence=None, other_rules_evidence=None):
    _required_units(units)
    d, requested, design, marked = (_number(val, key) for key, val in (
        ("design pressure", design_pressure), ("user pressure", user_required_maewp),
        ("design pressure rating", design_maewp), ("marked pressure rating", marked_maewp)))
    source = _text(user_evidence, "user specification")
    rules = _text(other_rules_evidence, "applicable Code evidence")
    threshold = SMALL_PRESSURE[units]
    if d is not None and d > threshold:
        status = "NOT_WITHIN_UG28_F_SMALL_EXTERNAL_PRESSURE"
    elif None in (d, requested, design, marked, source, rules):
        status = "HOLD"
    elif design < max(d, requested) or marked != design:
        status = "DESIGN_OR_MARK_INCONSISTENT"
    else:
        status = "CITED_PREREQUISITES_MET"
    return {"status": status, "small_external_pressure_threshold": threshold,
            "reference": "UG-28(f) and Endnote 21", "user_evidence": source, "other_rules_evidence": rules}
