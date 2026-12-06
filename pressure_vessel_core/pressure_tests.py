"""UG-99 and UG-100 pressure test requirements and UG-102 gages."""
from math import isclose

from .u1 import _all, _either, _flag, _negate, _number, _one_of
from .u3 import _text
from .ug23 import _positive
from .ug43 import _Checks


def _si(units):
    system = _one_of(units, ("SI", "US"), "units")
    if system is None:
        raise ValueError("Units are required")
    return system == "SI"


def _lt(value, limit):
    return value < limit and not isclose(value, limit, rel_tol=1e-14)


def _min(checks, name, value, minimum):
    checks.check(name, None if None in (value, minimum) else not _lt(value, minimum))


def _max(checks, name, value, maximum):
    checks.check(name, None if None in (value, maximum) else not _lt(maximum, value))


def _rows(records, names, key):
    if records is not None and not isinstance(records, list):
        raise ValueError(f"{key} records must be an array")
    seen = set()
    for record in records or []:
        if not isinstance(record, dict) or set(record) - set(names):
            raise ValueError(f"Unexpected {key} record field")
        label = _text(record.get(key), key)
        if label is None or label in seen:
            raise ValueError(f"Each {key} record needs a unique identifier")
        seen.add(label)
        yield label, record


def _lsr(materials, bolts, factor, checks):
    ratios = []
    missing = False
    for name, record in _rows(materials, ("material", "design_stress", "test_stress"), "material"):
        design = _positive(record.get("design_stress"), "allowable stress at design temperature")
        test = _positive(record.get("test_stress"), "allowable stress at test temperature")
        if None in (design, test):
            checks.missing.append(f"{name}:stress_ratio")
            missing = True
        else:
            ratios.append(test / design)
    if not materials:
        checks.missing.append("materials")
    if not ratios or missing:
        return None, []
    unbolted = min(ratios)
    included = []
    for name, bolt in _rows(bolts, ("material", "design_stress", "test_stress", "minimum_yield_at_test"), "material"):
        stress = _positive(bolt.get("design_stress"), "bolt allowable stress at design temperature")
        yield_strength = _positive(bolt.get("minimum_yield_at_test"), "bolt minimum yield at test temperature")
        if None in (stress, yield_strength):
            checks.missing.append(f"{name}:bolt_inclusion_basis")
            missing = True
        elif _lt(.9 * yield_strength, factor * unbolted * stress):
            actual = _positive(bolt.get("test_stress"), "bolt allowable stress at test temperature")
            included.append(name)
            if actual is None:
                checks.missing.append(f"{name}:stress_ratio")
                missing = True
            else:
                ratios.append(actual / stress)
    return (None if missing else min(ratios)), included


def hydrostatic_pressure(*, mode="standard", mawp=None, materials=None, bolts=None, gauge_differentials=None,
                         applied_gauge_pressure=None, applied_top_pressure=None, calculated_elements=None,
                         user_manufacturer_agreement=None, calculation_access_evidence=None,
                         load_and_design_evidence=None, visible_permanent_distortion=None, top_point="top"):
    """Evaluate the standard, calculated or intermediate UG-99 pressure basis."""
    selected = _one_of(mode, ("standard", "calculated", "intermediate"), "hydrostatic pressure route")
    if selected is None:
        raise ValueError("A hydrostatic test route is required")
    checks = _Checks()
    checks.cite("load_and_design_evidence", load_and_design_evidence)
    lsr, minimum_local, minimum_indicated, minimum_top = None, None, None, None
    bolts_used, governing = [], []
    indicated = _number(applied_gauge_pressure, "indicated hydrostatic test pressure")
    top = _number(applied_top_pressure, "actual test pressure at vessel top")
    datum = _text(top_point, "vessel top point identifier")
    compare_readings = indicated is not None and top is not None
    heads = {}
    if selected != "calculated" or compare_readings:
        for name, record in _rows(gauge_differentials, ("point", "point_minus_gauge_head"), "point"):
            head = _number(record.get("point_minus_gauge_head"), "signed static pressure at point relative to gage", minimum=None)
            heads[name] = head
            if head is None and selected != "calculated":
                checks.missing.append(f"{name}:static_head")
    head_at_top = heads.get(datum)
    if selected == "intermediate" or compare_readings:
        checks.check("top_minus_gauge_head", True if head_at_top is not None else None)
    if compare_readings and head_at_top is not None:
        checks.check("consistent_top_and_gauge_pressure",
                     isclose(top, indicated + head_at_top, rel_tol=1e-12, abs_tol=1e-12))
    if selected != "calculated":
        allowed = _positive(mawp, "maximum allowable working pressure or qualified design pressure under Endnote 36")
        if allowed is None:
            checks.missing.append("mawp")
        lsr, bolts_used = _lsr(materials, bolts, 1.3, checks)
        minimum_local = None if None in (allowed, lsr) else 1.3 * allowed * lsr
        if not heads:
            checks.missing.append("gauge_differentials")
        if minimum_local is not None and heads and None not in heads.values():
            minimum_indicated = max(minimum_local - head for head in heads.values())
            if head_at_top is not None:
                minimum_top = minimum_indicated + head_at_top
            if indicated is not None:
                _min(checks, "applied_gauge_pressure", indicated, minimum_indicated)

    calculated = None
    if selected != "standard" or calculated_elements is not None:
        if selected != "standard":
            checks.cite("user_manufacturer_agreement", user_manufacturer_agreement)
            checks.cite("calculation_access_evidence", calculation_access_evidence)
        adjusted = {}
        for name, record in _rows(calculated_elements, ("part", "test_basis", "head_above_top"), "part"):
            basis = _positive(record.get("test_basis"), "3-2 element basis for calculated test pressure")
            head = _number(record.get("head_above_top"), "hydrostatic head at the element", minimum=None)
            adjusted[name] = None if None in (basis, head) else 1.3 * basis - head
        if not adjusted or None in adjusted.values():
            checks.missing.append("calculated_elements")
        else:
            calculated = min(adjusted.values())
            governing = [name for name, value in adjusted.items() if isclose(value, calculated, rel_tol=1e-14)]
            if selected == "calculated":
                checks.check("applied_top_pressure", None if top is None else isclose(top, calculated, rel_tol=1e-14))
            elif selected == "intermediate":
                if minimum_top is not None and _lt(calculated, minimum_top):
                    checks.issues.append("no_permitted_pressure_range")
                _max(checks, "applied_top_pressure", top, calculated)
                if indicated is None:
                    checks.missing.append("applied_gauge_pressure")
    result = checks.result(lsr=lsr, included_bolts=bolts_used, minimum_local_test_pressure=minimum_local,
                           minimum_gauge_pressure=minimum_indicated, minimum_top_test_pressure=minimum_top,
                           calculated_top_pressure=calculated,
                           governing_elements=governing, reference="UG-99(b) through (d)")
    if _flag(visible_permanent_distortion) and None not in (top, calculated) and _lt(calculated, top):
        result["status"] = "INSPECTOR_DISPOSITION_REQUIRED"
    elif selected == "standard" and indicated is None and result["status"] == "SATISFIES_CHECKED_REQUIREMENTS":
        result["status"] = "CALCULATED"
    return result


def combination(*, mode, independent_chambers_tested=None, higher_chamber_mawp=None, common_design_differential=None,
                temperature_ratio=None, actual_common_test_differential=None, common_inspected_before_chambers=None,
                simultaneously_tested=None, maximum_simultaneous_differential=None, mark_and_data_report_evidence=None):
    """Check separate or simultaneous test evidence for combination chambers."""
    selected = _one_of(mode, ("independent", "dependent"), "combination chamber relationship")
    if selected is None:
        raise ValueError("A combination chamber relationship is required")
    checks = _Checks()
    common = _number(common_design_differential, "design or marked common differential pressure")
    ratio = _positive(temperature_ratio, "common element test-to-design stress ratio")
    actual = _number(actual_common_test_differential, "tested differential pressure across common element")
    minimum = None
    if selected == "independent":
        checks.check("independent_chambers_tested", _flag(independent_chambers_tested))
        higher = _number(higher_chamber_mawp, "higher adjacent chamber MAWP")
        if None in (common, higher):
            checks.missing.append("common_differential_basis")
        elif common > higher:
            minimum = None if ratio is None else common * ratio
            _min(checks, "common_test_differential", actual, minimum)
    else:
        minimum = None if None in (common, ratio) else 1.3 * common * ratio
        _min(checks, "common_test_differential", actual, minimum)
        checks.check("common_inspected_before_chambers", _flag(common_inspected_before_chambers))
        checks.check("simultaneously_tested", _flag(simultaneously_tested))
        _max(checks, "maximum_simultaneous_differential", _number(maximum_simultaneous_differential, "maximum simultaneous differential"), actual)
        checks.cite("mark_and_data_report_evidence", mark_and_data_report_evidence)
    return checks.result(minimum_common_test_differential=minimum, reference="UG-99(e)")


def vacuum(*, mode, vacuum_only, specified_external_design_pressure=None, measured_pressure=None,
           pressure_test_evidence=None, lowest_absolute_internal_pressure=None, section_v_procedure_evidence=None,
           personnel_evidence=None):
    """Check the UG-99(f) choice for a single-wall vessel or individual chamber."""
    selected = _one_of(mode, ("internal_hydrostatic", "internal_pneumatic", "absolute_vacuum"), "vacuum test route")
    if selected is None:
        raise ValueError("A vacuum test route is required")
    checks = _Checks()
    checks.check("vacuum_only", _flag(vacuum_only))
    measured = _number(measured_pressure, "measured pressure")
    target = None
    if selected == "absolute_vacuum":
        absolute = _number(lowest_absolute_internal_pressure, "lowest design absolute internal pressure")
        checks.check("absolute_vacuum_pressure", None if None in (measured, absolute) else isclose(measured, absolute, rel_tol=1e-14))
        checks.cite("section_v_procedure_evidence", section_v_procedure_evidence)
        checks.cite("personnel_evidence", personnel_evidence)
    else:
        design = _number(specified_external_design_pressure, "specified external design pressure")
        target = None if design is None else 1.3 * design
        _min(checks, "measured_pressure", measured, target)
        checks.cite("pressure_test_evidence", pressure_test_evidence)
    return checks.result(minimum_test_pressure=target, reference="UG-99(f)")


def pneumatic_pressure(*, mawp=None, materials=None, bolts=None, enameled=False, calculated_test_basis=None,
                       applied_test_pressure=None, load_and_design_evidence=None, loads_covered_at_every_point=None):
    """Evaluate UG-100 minimum and maximum pressure requirements."""
    checks = _Checks()
    checks.cite("load_and_design_evidence", load_and_design_evidence)
    checks.check("loads_covered_at_every_point", _flag(loads_covered_at_every_point))
    m = _positive(mawp, "MAWP to be marked")
    basis = _positive(calculated_test_basis, "3-2 basis for calculated test pressure")
    actual = _number(applied_test_pressure, "applied pneumatic test pressure")
    lsr, bolts_used = None, []
    max_pressure = None if basis is None else 1.1 * basis
    if _flag(enameled):
        minimum = m
        if None not in (m, max_pressure):
            max_pressure = min(m, max_pressure)
    else:
        lsr, bolts_used = _lsr(materials, bolts, 1.1, checks)
        minimum = None if None in (m, lsr) else 1.1 * m * lsr
    if None not in (minimum, max_pressure) and _lt(max_pressure, minimum):
        checks.issues.append("no_permitted_pressure_range")
    _min(checks, "test_pressure_lower_limit", actual, minimum)
    _max(checks, "test_pressure_upper_limit", actual, max_pressure)
    return checks.result(minimum_test_pressure=minimum, maximum_test_pressure=max_pressure,
                         lsr=lsr, included_bolts=bolts_used, reference="UG-100(b)")


def _ready(checks, fabrication, examinations):
    checks.check("fabrication_complete_or_eligible_exception", _flag(fabrication))
    checks.check("required_exams_complete_or_post_test", _flag(examinations))


def _coating(checks, coated, lined, lethal, allowed, leak_evidence, waiver, glass=False, glass_evidence=None):
    coats, lining, service = _flag(coated), _flag(lined), _flag(lethal)
    if None in (coats, lining, service):
        checks.missing.append("pretest_coating_and_service_scope")
    if not (coats or lining):
        return
    if service:
        checks.issues.append("lethal_service_pretest_coating")
        return
    if _flag(glass):
        checks.cite("glass_lined_evidence", glass_evidence)
        return
    if coats:
        checks.check("user_allows_coating", _flag(allowed))
    if _text(waiver, "user or designated agent approval of pre-coating leak test waiver") is None:
        checks.cite("precoating_leak_test_evidence", leak_evidence)


def _inspection(checks, *, pneumatic, phase, required_pressure, inspection_pressure, all_joints_inspected,
                leakage, temporary_leak_diverted, lethal_service, suitable_gas_test_evidence,
                manufacturer_inspector_agreement, hidden_seams_examined_before_assembly):
    selected = _one_of(phase, ("visual", "gas_substitution"), "test inspection route")
    if selected is None:
        checks.missing.append("inspection_mode")
        return None
    if selected == "gas_substitution":
        checks.cite("suitable_gas_test_evidence", suitable_gas_test_evidence)
        checks.cite("manufacturer_inspector_agreement", manufacturer_inspector_agreement)
        checks.check("hidden_seams_examined_before_assembly", _flag(hidden_seams_examined_before_assembly))
        checks.check("nonlethal_for_visual_waiver", _negate(_flag(lethal_service)))
    else:
        pressure = _number(inspection_pressure, "joint inspection pressure")
        if pneumatic:
            checks.check("inspection_pressure", None if None in (pressure, required_pressure) else isclose(pressure, required_pressure, rel_tol=1e-14))
        else:
            _min(checks, "inspection_pressure", pressure, required_pressure)
        checks.check("all_joints_inspected", _flag(all_joints_inspected))
    observed = _one_of(leakage, ("none", "temporary_weld_connection_closure", "pressure_boundary"), "observed test leakage")
    if selected == "visual" and observed is None:
        checks.missing.append("leakage")
    elif observed == "temporary_weld_connection_closure" and not pneumatic:
        checks.check("temporary_leak_diverted", _flag(temporary_leak_diverted))
    elif observed == "pressure_boundary":
        checks.issues.append("pressure_boundary_leakage")
    return observed


def hydrostatic_conditions(*, units, test_pressure, fabrication_complete_or_eligible_exception=None,
                           required_exams_complete_or_post_test=None, coated_before_test=None,
                           internally_lined_before_test=None, lethal_service=None, user_allows_coating=None,
                           glass_lined=False, glass_lined_evidence=None, precoating_leak_test_evidence=None,
                           user_leak_waiver_evidence=None, test_liquid_nonhazardous=None, liquid_temperature=None,
                           liquid_boiling_temperature=None, combustible_liquid=None, liquid_flash_point=None,
                           near_atmospheric_temperature=None, vessel_and_contents_equalized=None, vented_high_points=None,
                           test_equipment_tight=None, low_pressure_items_disconnected=None, inspection_mode=None,
                           inspection_pressure=None, all_joints_inspected=None, leakage=None, temporary_leak_diverted=None,
                           suitable_gas_test_evidence=None, manufacturer_inspector_agreement=None,
                           hidden_seams_examined_before_assembly=None, minimum_design_metal_temperature=None):
    """Check readiness, test-medium and inspection evidence for a hydrostatic test."""
    si = _si(units)
    test = _positive(test_pressure, "applied test pressure")
    mdmt = _number(minimum_design_metal_temperature, "minimum design metal temperature", minimum=None)
    checks = _Checks()
    _ready(checks, fabrication_complete_or_eligible_exception, required_exams_complete_or_post_test)
    checks.check("test_liquid_nonhazardous", _flag(test_liquid_nonhazardous))
    t = _number(liquid_temperature, "test liquid temperature", minimum=None)
    boil = _number(liquid_boiling_temperature, "test liquid boiling point", minimum=None)
    checks.check("liquid_below_boiling", None if None in (t, boil) else _lt(t, boil))
    combustible = _flag(combustible_liquid)
    if combustible is None:
        checks.missing.append("combustible_liquid")
    elif combustible:
        flash = _number(liquid_flash_point, "liquid flash point", minimum=None)
        if flash is None:
            checks.missing.append("liquid_flash_point")
        elif _lt(flash, 43 if si else 110):
            checks.check("near_atmospheric_temperature", _flag(near_atmospheric_temperature))
    checks.check("vessel_and_contents_equalized", _flag(vessel_and_contents_equalized))
    checks.check("vented_high_points", _flag(vented_high_points))
    checks.check("test_equipment_tight", _flag(test_equipment_tight))
    checks.check("low_pressure_items_disconnected", _flag(low_pressure_items_disconnected))
    minimum_inspection = None if test is None else test / 1.3
    _inspection(checks, pneumatic=False, phase=inspection_mode, required_pressure=minimum_inspection,
                inspection_pressure=inspection_pressure, all_joints_inspected=all_joints_inspected, leakage=leakage,
                temporary_leak_diverted=temporary_leak_diverted, lethal_service=lethal_service,
                suitable_gas_test_evidence=suitable_gas_test_evidence, manufacturer_inspector_agreement=manufacturer_inspector_agreement,
                hidden_seams_examined_before_assembly=hidden_seams_examined_before_assembly)
    _coating(checks, coated_before_test, internally_lined_before_test, lethal_service, user_allows_coating,
             precoating_leak_test_evidence, user_leak_waiver_evidence, glass_lined, glass_lined_evidence)
    guidance_cap = 48 if si else 120
    return checks.result(minimum_inspection_pressure=minimum_inspection,
                         recommended_metal_temperature=None if mdmt is None else min(mdmt + (17 if si else 30), guidance_cap),
                         recommended_inspection_temperature_ceiling=guidance_cap,
                         recommended_relief_setting=None if test is None else 4 * test / 3,
                         reference="UG-99(a) and (g) through (k)")


def pneumatic_conditions(*, units, test_pressure, vessel_cannot_safely_fill_with_water=None, not_readily_dried=None,
                         testing_liquid_traces_prohibited=None, hydro_parts_possible=None, hydro_parts_pretested=None,
                         fabrication_complete_or_eligible_exception=None, required_exams_complete_or_post_test=None,
                         minimum_design_metal_temperature=None, test_metal_temperature=None, initial_ramp_pressure=None,
                         increment_and_hold_evidence=None, inspection_mode=None, inspection_pressure=None,
                         all_joints_inspected=None, leakage=None, lethal_service=None, suitable_gas_test_evidence=None,
                         manufacturer_inspector_agreement=None, hidden_seams_examined_before_assembly=None,
                         coated_before_test=None, internally_lined_before_test=None, user_allows_coating=None,
                         precoating_leak_test_evidence=None, user_leak_waiver_evidence=None):
    """Check pneumatic test eligibility, temperature, progression and inspection."""
    si = _si(units)
    test = _positive(test_pressure, "applied pneumatic test pressure")
    checks = _Checks()
    _ready(checks, fabrication_complete_or_eligible_exception, required_exams_complete_or_post_test)
    hydro_ok = _either(_negate(_flag(hydro_parts_possible)), _flag(hydro_parts_pretested))
    dry_route = _all(_flag(not_readily_dried), _flag(testing_liquid_traces_prohibited), hydro_ok)
    eligible = _either(_flag(vessel_cannot_safely_fill_with_water), dry_route)
    checks.check("pneumatic_test_eligibility", eligible)
    mdmt = _number(minimum_design_metal_temperature, "minimum design metal temperature", minimum=None)
    actual = _number(test_metal_temperature, "metal test temperature", minimum=None)
    minimum = None if mdmt is None else mdmt + (17 if si else 30)
    _min(checks, "test_metal_temperature", actual, minimum)
    ramp = _number(initial_ramp_pressure, "pressure at end of initial gradual ramp")
    _max(checks, "initial_ramp_pressure", ramp, None if test is None else test / 2)
    checks.cite("increment_and_hold_evidence", increment_and_hold_evidence)
    required_inspection = None if test is None else test / 1.1
    observed = _inspection(checks, pneumatic=True, phase=inspection_mode, required_pressure=required_inspection,
                           inspection_pressure=inspection_pressure, all_joints_inspected=all_joints_inspected,
                           leakage=leakage, temporary_leak_diverted=None, lethal_service=lethal_service,
                           suitable_gas_test_evidence=suitable_gas_test_evidence,
                           manufacturer_inspector_agreement=manufacturer_inspector_agreement,
                           hidden_seams_examined_before_assembly=hidden_seams_examined_before_assembly)
    _coating(checks, coated_before_test, internally_lined_before_test, lethal_service, user_allows_coating,
             precoating_leak_test_evidence, user_leak_waiver_evidence)
    result = checks.result(minimum_metal_temperature=minimum, required_inspection_pressure=required_inspection,
                           reference="UG-100(a) and (c) through (e)")
    if observed == "pressure_boundary":
        result["status"] = "CORRECT_AND_RETEST"
    return result


def gage(*, intended_max_test_pressure, connection, readily_visible_to_operator=None, additional_visible_gage=None,
         additional_gage_evidence=None, gage_type=None, full_scale=None, digital_accuracy_equal_or_better=None,
         calibration_method=None, calibration_evidence=None, suspected_error=None, recalibration_evidence=None,
         large_vessel=None):
    """Check pressure test gage connection, visibility, range and calibration evidence."""
    p = _positive(intended_max_test_pressure, "intended maximum test pressure")
    hooked = _one_of(connection, ("direct", "line_without_intermediate_valves", "line_with_intermediate_valves"), "gage connection")
    kind = _one_of(gage_type, ("dial", "digital"), "indicating gage type")
    scale = _positive(full_scale, "indicating gage full-scale range")
    checks = _Checks()
    checks.check("connection", None if hooked is None else hooked != "line_with_intermediate_valves")
    display = _flag(readily_visible_to_operator)
    if display is None:
        checks.missing.append("readily_visible_to_operator")
    elif not display:
        extra = _flag(additional_visible_gage)
        checks.check("additional_visible_gage", extra)
        if extra:
            checks.cite("additional_gage_evidence", additional_gage_evidence)
    low, high = (None, None) if p is None else (1.5 * p, 4 * p)
    if kind is None:
        checks.missing.append("gage_type")
    elif kind == "dial":
        checks.within("dial_scale", scale, minimum=low, maximum=high)
    else:
        _min(checks, "digital_scale", scale, p)
        checks.check("digital_accuracy_equal_or_better", _flag(digital_accuracy_equal_or_better))
    calibrated = _one_of(calibration_method, ("dead_weight", "calibrated_master_gage", "other"), "gage calibration method")
    checks.check("calibration_method", None if calibrated is None else calibrated != "other")
    checks.cite("calibration_evidence", calibration_evidence)
    if _flag(suspected_error) is None:
        checks.missing.append("suspected_error")
    elif suspected_error:
        checks.cite("recalibration_evidence", recalibration_evidence)
    return checks.result(minimum_dial_scale=low, maximum_dial_scale=high,
                         preferred_dial_scale=None if p is None else 2 * p,
                         recording_gage_recommended=_flag(large_vessel), reference="UG-102")


def pneumatic_combined(*, partly_filled, reviewed_sections, liquid_level_evidence=None,
                       ug100_pressure_temperature_evidence=None):
    """Check the partially filled alternative in Endnote 37."""
    checks = _Checks()
    checks.check("partly_filled", _flag(partly_filled))
    checks.cite("liquid_level_evidence", liquid_level_evidence)
    checks.cite("ug100_pressure_temperature_evidence", ug100_pressure_temperature_evidence)
    qualified = []
    for name, record in _rows(reviewed_sections, ("section", "combined_stress", "allowable_stress", "joint_efficiency"), "section"):
        combined = _number(record.get("combined_stress"), "combined test stress")
        stress = _positive(record.get("allowable_stress"), "material allowable stress")
        efficiency = _positive(record.get("joint_efficiency"), "applicable joint efficiency")
        if efficiency is not None and efficiency > 1:
            raise ValueError("Joint efficiency cannot exceed one")
        limit = None if None in (stress, efficiency) else 1.3 * stress * efficiency
        _max(checks, f"{name}:combined_stress", combined, limit)
        qualified.append({"section": name, "stress_limit": limit})
    if not qualified:
        checks.missing.append("reviewed_sections")
    return checks.result(sections=qualified, reference="UG-100 and Endnote 37")
