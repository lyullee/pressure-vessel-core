"""Opening reinforcement calculations and evidence checks."""

from math import isclose
from .u1 import _flag, _number, _one_of
from .u3 import _text
from .ug23 import _positive


_EXCEPTIONS = {"small_opening": "UG-36(c)(3)", "flat_head": "UG-39", "reducer": "UG-36(e)",
               "large_head_opening": "UG-36(b)(2)", "ligaments": "UG-53"}


def correction_factor(*, pressure_side, vessel_part, integrally_reinforced=None, use_chart=False,
                      plane_angle=None, read_factor=None, chart_evidence=None):
    """Use the 1.0 rule or a reviewed reading from the Figure UG-37 curve."""
    side = _one_of(pressure_side, ("internal", "external"), "pressure side")
    part = _one_of(vessel_part, ("cylindrical_shell", "conical_shell", "spherical_shell", "formed_head"), "vessel part")
    if side is None or part is None:
        raise ValueError("Pressure side and vessel part are required")
    integral = _flag(integrally_reinforced)
    chart = _flag(use_chart)
    out = {"status": "CALCULATED", "factor": 1., "basis": "RULE_DEFAULT", "reference": "Figure UG-37"}
    if side == "external" or part not in ("cylindrical_shell", "conical_shell") or integral is False or chart is False:
        return out
    angle = _number(plane_angle, "angle to the longitudinal axis")
    reading = _number(read_factor, "graphical factor", minimum=.5)
    source = _text(chart_evidence, "edition and Figure UG-37 reading")
    if angle is not None and angle > 90 or reading is not None and reading > 1:
        raise ValueError("Figure UG-37 limits the angle to 0–90 degrees and F to 0.50–1.00")
    if angle is None or not integral or not chart:
        return {**out, "status": "HOLD", "factor": None, "basis": "CHART_APPLICABILITY_OR_ANGLE_REQUIRED"}
    if angle in (0, 90):
        return {**out, "factor": 1. if angle == 0 else .5, "basis": "FIGURE_ENDPOINT"}
    if reading is None or source is None:
        return {**out, "status": "HOLD", "factor": None, "basis": "CHART_READING_REQUIRED"}
    return {**out, "status": "EVIDENCED", "factor": reading, "basis": "CITED_CHART_READING", "evidence": source}


def figure_areas(*, pressure_side, attachment, finished_diameter, shell_wall, nozzle_wall,
                 required_shell_wall, required_nozzle_wall, shell_opening_efficiency,
                 vessel_stress, nozzle_stress, correction_factor_f=1., factor_evidence=None,
                 inward_height=0., inward_wall=0., outward_eligible_height=None,
                 outward_weld_leg=0., inward_weld_leg=0., pad=None, reinforcement_limits_evidence=None):
    """Evaluate area terms on one plane using the two Figure UG-37.1 configurations."""
    side = _one_of(pressure_side, ("internal", "external"), "pressure side")
    fit = _one_of(attachment, ("inserted", "abutting"), "nozzle attachment")
    if side is None or fit is None:
        raise ValueError("Pressure side and nozzle attachment are required")

    dimensions = {name: _positive(value, name) for name, value in (
        ("finished_diameter", finished_diameter), ("shell_wall", shell_wall), ("nozzle_wall", nozzle_wall),
        ("shell_opening_efficiency", shell_opening_efficiency), ("vessel_stress", vessel_stress),
        ("nozzle_stress", nozzle_stress))}
    dimensions.update({name: _number(value, name) for name, value in (
        ("required_shell_wall", required_shell_wall), ("required_nozzle_wall", required_nozzle_wall),
        ("inward_height", inward_height), ("inward_wall", inward_wall),
        ("outward_weld_leg", outward_weld_leg), ("inward_weld_leg", inward_weld_leg))})
    outside_height = _number(outward_eligible_height, "eligible height outside shell")
    factor = _number(correction_factor_f, "F", minimum=.5)
    limits = _text(reinforcement_limits_evidence, "UG-40 and corroded dimension evidence")
    source = _text(factor_evidence, "eligible Figure UG-37 factor evidence")
    missing = [name for name, value in dimensions.items() if value is None]
    if limits is None:
        missing.append("reinforcement_limits_evidence")
    if factor is None:
        missing.append("correction_factor_f")
    elif factor > 1 or side == "external" and factor != 1:
        raise ValueError("F is at most 1 and must equal 1 for external pressure")
    elif factor != 1 and source is None:
        missing.append("factor_evidence")
    if missing:
        return {"status": "HOLD", "missing": missing, "required_area": None, "total_available": None}

    d, t, tn = (dimensions[name] for name in ("finished_diameter", "shell_wall", "nozzle_wall"))
    tr, trn = dimensions["required_shell_wall"], dimensions["required_nozzle_wall"]
    e1, sv, sn = (dimensions[name] for name in ("shell_opening_efficiency", "vessel_stress", "nozzle_stress"))
    h, ti = dimensions["inward_height"], dimensions["inward_wall"]
    leg_out, leg_in = dimensions["outward_weld_leg"], dimensions["inward_weld_leg"]
    if e1 > 1:
        raise ValueError("Shell opening joint efficiency cannot exceed 1")
    if fit == "abutting" and any((h, ti, leg_in)):
        raise ValueError("The abutting figure configuration has no inward nozzle or weld credit")
    if h > 0 and ti == 0:
        raise ValueError("An inward projection requires its wall thickness")

    fr2 = min(sn / sv, 1.)
    fr1 = fr2 if fit == "inserted" else 1.
    fr3 = fr4 = None
    required = (d + 2 * tn * (1 - fr1)) * tr * factor
    if side == "external":
        required *= .5
    shell_excess = e1 * t - factor * tr
    a1 = max(d * shell_excess, 2 * (t + tn) * shell_excess) - 2 * tn * shell_excess * (1 - fr1)
    a3 = 2 * min(2.5 * t, 2.5 * ti, h) * ti * fr2
    a41, a42, a43, a5 = leg_out**2 * fr2, 0., leg_in**2 * fr2, 0.
    te = 0.
    if pad is not None:
        fields = {"credited_diameter", "height", "allowable_stress", "outer_weld_leg", "area_multiplier"}
        if not isinstance(pad, dict) or set(pad) - fields:
            raise ValueError("Unexpected reinforcing element field")
        dp = _positive(pad.get("credited_diameter"), "credited pad diameter")
        te = _positive(pad.get("height"), "credited pad height")
        sp = _positive(pad.get("allowable_stress"), "allowable pad stress")
        leg_pad = _number(pad.get("outer_weld_leg", 0.), "outer element weld leg")
        pad_multiplier = _number(pad.get("area_multiplier", 1.), "segmental A5 multiplier")
        if None in (dp, te, sp, leg_pad, pad_multiplier):
            return {"status": "HOLD", "missing": ["pad_dimensions_stress_and_basis"],
                    "required_area": None, "total_available": None}
        if pad_multiplier not in (.75, 1.) or dp < d + 2 * tn:
            raise ValueError("Invalid credited pad diameter or segmental multiplier")
        fr3, fr4 = min(sn / sv, sp / sv, 1.), min(sp / sv, 1.)
        a41, a42 = leg_out**2 * fr3, leg_pad**2 * fr4
        a5 = (dp - d - 2 * tn) * te * fr4 * pad_multiplier
    outer_height = min(2.5 * t, 2.5 * tn + te)
    if outside_height is not None:
        outer_height = min(outer_height, outside_height)
    a2 = 2 * (tn - trn) * fr2 * outer_height
    areas = {"A1": a1, "A2": a2, "A3": a3, "A41": a41, "A42": a42, "A43": a43, "A5": a5}
    total = sum(areas.values())
    sufficient = total >= required or isclose(total, required, rel_tol=1e-15)
    return {"status": "PLANE_AREA_SUFFICIENT" if sufficient else "PLANE_AREA_INSUFFICIENT", "missing": [],
            "required_area": required, "total_available": total, "areas": areas,
            "strength_factors": {"fr1": fr1, "fr2": fr2, "fr3": fr3, "fr4": fr4},
            "limits_evidence": limits, "reference": "Figure UG-37.1"}


def material_basis(*, component, product, specified_wall=None, pipe_undertolerance=None,
                   product_stress=None, corresponding_seamless_exists=None, seamless_stress=None,
                   stress_evidence=None):
    """Select the used and required wall bases and stress basis of UG-37(a)."""
    role = _one_of(component, ("vessel", "nozzle", "reinforcing_element"), "component")
    form = _one_of(product, ("plate", "seamless_pipe", "seamless_tubing", "welded_pipe", "welded_tubing", "other"),
                   "product form")
    if role is None or form is None:
        raise ValueError("Component and product form are required")
    wall = _positive(specified_wall, "specified corroded wall")
    undertolerance = _number(pipe_undertolerance, "manufacturing undertolerance of pipe")
    listed = _positive(product_stress, "allowable product stress")
    seamless = _positive(seamless_stress, "allowable stress of corresponding seamless product")
    stress_source = _text(stress_evidence, "UG-23 material stress evidence")
    stress = listed
    if form in ("welded_pipe", "welded_tubing"):
        exists = _flag(corresponding_seamless_exists)
        stress = None
        if exists:
            stress = seamless
        elif exists is False and listed is not None:
            stress = listed / .85
    if role == "vessel" and form in ("seamless_pipe", "welded_pipe"):
        if None in (wall, undertolerance):
            wall = None
        elif undertolerance >= wall:
            raise ValueError("Pipe undertolerance must be less than specified wall")
        else:
            wall -= undertolerance
    status = "EVIDENCED" if stress_source and stress is not None and (role == "reinforcing_element" or wall is not None) else "HOLD"
    return {"status": status, "wall_basis": wall, "allowable_stress": stress if stress_source else None,
            "required_wall_efficiency": 1., "reference": "UG-37(a), UG-16(e), and Endnote 29"}


def _check(name, fact, issues, missing):
    if fact is None:
        missing.append(name)
    elif not fact:
        issues.append(name)


def _status(issues, missing):
    return "DOES_NOT_SATISFY" if issues else "HOLD" if missing else "SATISFIES_CHECKED_REQUIREMENTS"


def _array(value, name):
    if not isinstance(value, list):
        raise ValueError(f"{name} must be an array")
    return value


def _fields(value, fields):
    if not isinstance(value, dict) or set(value) - set(fields):
        raise ValueError("Unexpected assessment record field")


def _identifier(value, name, known):
    identifier = _text(value, name)
    if identifier is None or identifier in known:
        raise ValueError(f"Each {name} needs a unique identifier")
    known.add(identifier)
    return identifier


def _plane_areas(planes, prefix, single, issues, missing):
    names = set()
    for record in _array(planes, "planes"):
        _fields(record, ("plane", "required_area", "available_area", "left_area", "right_area"))
        plane = _identifier(record.get("plane"), "plane", names)
        location = f"{prefix}:{plane}"
        required = _number(record.get("required_area"), "required area")
        available = _number(record.get("available_area"), "available area", minimum=None)
        _check(f"{location}:total", None if None in (required, available) else available >= required,
               issues, missing)
        if single:
            left = _number(record.get("left_area"), "left reinforcement area", minimum=None)
            right = _number(record.get("right_area"), "right reinforcement area", minimum=None)
            if None not in (available, left, right) and not isclose(left + right, available, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError("Side areas must add to the available area in the same plane")
            for name, area in (("left_area", left), ("right_area", right)):
                _check(f"{location}:{name}", None if None in (area, required) else area >= required / 2,
                       issues, missing)
    if not names:
        missing.append(f"{prefix}:planes")


def opening_review(*, exception=None, exception_evidence=None, single_opening=None, external_loads=None,
                   outside_loads_u2g_evidence=None, planes_evidence=None, shells=None):
    """Review pressure directions and area distribution in every required shell and plane."""
    exception = _one_of(exception, _EXCEPTIONS, "UG-37(b) exception")
    if exception:
        evidence = _text(exception_evidence, "UG-37(b) exception evidence")
        return {"status": "ROUTED_EXCEPTION" if evidence else "HOLD", "reference": _EXCEPTIONS[exception]}
    issues, missing = [], []
    single = _flag(single_opening)
    external = _flag(external_loads)
    if single is None:
        missing.append("single_opening")
    if external is None:
        missing.append("external_loads")
    if external and _text(outside_loads_u2g_evidence, "external applied loads U-2(g) review") is None:
        missing.append("outside_loads_u2g_evidence")
    if _text(planes_evidence, "complete required shells and planes with independent area evidence") is None:
        missing.append("planes_evidence")
    names = set()
    for record in _array([] if shells is None else shells, "shells"):
        _fields(record, ("shell", "service", "cases"))
        shell = _identifier(record.get("shell"), "shell", names)
        service = _one_of(record.get("service"), ("internal", "external", "alternate"), "shell pressure service")
        if service is None:
            raise ValueError("Shell pressure service is required")
        required = ("internal", "external") if service == "alternate" else (service,)
        sides = set()
        for case in _array(record.get("cases", []), "shell pressure cases"):
            _fields(case, ("side", "planes"))
            side = _one_of(case.get("side"), required, "applicable pressure side")
            if side is None or side in sides:
                raise ValueError("Each applicable pressure direction needs a unique case")
            sides.add(side)
            _plane_areas(case.get("planes", []), f"{shell}:{side}", single, issues, missing)
        missing.extend(f"{shell}:{side}" for side in required if side not in sides)
    if not names:
        missing.append("shells")
    return {"status": _status(issues, missing), "issues": issues, "missing": missing,
            "reference": "UG-37(b) through (f) and (i)", "area_rule": "Figure UG-37.1"}


def pad_review(*, units, vessel_part, segments, butt_welds=None, weld_inventory_evidence=None):
    """Check venting and segment joints of an external reinforcing element."""
    system = _one_of(units, ("SI", "US"), "units")
    part = _one_of(vessel_part, ("cylindrical_shell", "conical_shell", "spherical_shell", "formed_head"), "vessel part")
    if None in (system, part):
        raise ValueError("Units and vessel part are required")
    vent_max = 11 if system == "SI" else 7/16
    issues, missing = [], []
    names = set()
    for segment in _array(segments, "pad segments"):
        _fields(segment, ("id", "vents"))
        name = _identifier(segment.get("id"), "pad segment", names)
        vents = segment.get("vents")
        if vents is None:
            missing.append(f"{name}:vents")
            continue
        if not _array(vents, "vents"):
            issues.append(f"{name}:vent_required")
        for index, vent in enumerate(vents):
            _fields(vent, ("diameter", "thread", "plugged", "plug_sustains_pressure"))
            prefix = f"{name}:{index}"
            d = _positive(vent.get("diameter"), "vent diameter")
            _one_of(vent.get("thread"), ("unthreaded", "straight", "tapered"), "vent thread")
            _check(f"{prefix}:vent_diameter", None if d is None else d <= vent_max, issues, missing)
            plugged = _flag(vent.get("plugged"))
            if plugged is None:
                missing.append(f"{prefix}:plugged")
            if plugged:
                pressure = _flag(vent.get("plug_sustains_pressure"))
                _check(f"{prefix}:nonpressure_plug", None if pressure is None else not pressure, issues, missing)

    multiplier = 1.
    if not names:
        missing.append("pad_segments")
    if len(names) > 1:
        if _text(weld_inventory_evidence, "complete segment butt weld inventory") is None:
            missing.append("weld_inventory_evidence")
        examined, angled = [], []
        for index, weld in enumerate(_array([] if butt_welds is None else butt_welds, "segment butt welds")):
            _fields(weld, ("full_penetration", "part_uw_evidence", "method", "exam_evidence", "angle"))
            _check(f"{index}:full_penetration", _flag(weld.get("full_penetration")), issues, missing)
            if _text(weld.get("part_uw_evidence"), "Part UW requirements for segment butt weld") is None:
                missing.append(f"{index}:part_uw_evidence")
            method = _one_of(weld.get("method"), ("RT", "UT", "other"), "segment weld examination method")
            exam = _text(weld.get("exam_evidence"), "RT or UT confirmation of full penetration")
            angle = _number(weld.get("angle"), "angle to cylinder longitudinal axis")
            if angle is not None and angle > 90:
                raise ValueError("Weld angle must be between 0 and 90 degrees")
            examined.append(method in ("RT", "UT") and bool(exam))
            angled.append(angle is not None and angle >= 45)
        if not examined:
            missing.append("butt_welds")
        if not (all(examined) or part == "cylindrical_shell" and all(angled)):
            multiplier = .75
    return {"status": _status(issues, missing), "issues": issues, "missing": missing,
            "area_multiplier": None if issues or missing else multiplier,
            "maximum_vent_diameter": vent_max, "reference": "UG-37(g) and UG-37(h)"}
