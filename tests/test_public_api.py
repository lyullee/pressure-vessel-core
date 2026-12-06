"""Exercise the standalone public contract using fictional inputs."""

import json
import unittest

from pressure_vessel_core import SUPPORTED_SELECTORS, dispatch


class PublicApiTests(unittest.TestCase):
    def test_readme_hoop_thickness(self):
        result = dispatch("ug27.c1", dict(pressure_mpa=1, radius_mm=500, stress_mpa=120, efficiency=0.9))
        self.assertAlmostEqual(result["required_thickness_mm"], 500 / 107.4)
        self.assertEqual(result["edition"], "2017")
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_axial_formula_thickness(self):
        result = dispatch("ug27.c2", dict(pressure_mpa=1, radius_mm=500, stress_mpa=120, efficiency=0.9))
        self.assertAlmostEqual(result["required_thickness_mm"], 500 / 216.4)

    def test_user_supplied_material_stress(self):
        material = {
            "specification": "Fictional-F1", "grade": "F", "part": "UCS", "bolting": False,
            "unit_system": "SI", "data_table": "Section II-D/1A",
            "table_reference": "Synthetic stress data", "all_grade_limits_evidence": "Fictional grade basis",
            "values": [{"temperature": 20, "stress": 120}, {"temperature": 80, "stress": 108}],
        }
        result = dispatch("ug23.tensile", dict(units="SI", temperature=50, material=material))
        self.assertEqual(result["allowable_tensile_stress"], 114)
        del material["values"]
        result = dispatch("ug23.tensile", dict(units="SI", temperature=50, material=material))
        self.assertEqual(result["status"], "HOLD")
        self.assertIsNone(result["allowable_tensile_stress"])

    def test_user_supplied_figure_and_curve(self):
        inputs = dict(units="SI", shape="cylinder", outside_size=1000, thickness=10,
                      design_pressure=0.1, design_temperature=30, design_length=1000,
                      max_expected_external_difference=0.1, joint="seamless", lap_joint=False)
        self.assertEqual(dispatch("ug28.pressure", inputs)["reason"], "EXTERNAL_MATERIAL_DATA_NEEDED")
        inputs.update(material_data_source="chart", material_basis=dict(
            specification="Fictional-F1", grade="F", units="SI", edition="2017", reference="Synthetic curve"),
            material_curves=[dict(temperature=30, modulus=190000, points=[[0.001, 25], [0.003, 55]])])
        self.assertEqual(dispatch("ug28.pressure", inputs)["reason"], "FIGURE_G_READING_NEEDED")
        inputs["geometry_reading"] = dict(a=0.002, diameter_thickness_ratio=100, chart_length_ratio=1,
                                          reference="Synthetic geometry read")
        result = dispatch("ug28.pressure", inputs)
        self.assertEqual(result["status"], "PRESSURE_CAPACITY_SUFFICIENT")
        self.assertAlmostEqual(result["factor_b"], 40)
        self.assertAlmostEqual(result["allowable_external_pressure"], 4 * 40 / 300)

    def test_user_supplied_charpy_criteria(self):
        inputs = dict(units="SI", initial_values=[31, 35, 38], required_average=30, required_single=25)
        self.assertEqual(dispatch("ug84.acceptance", inputs)["status"], "HOLD")
        inputs["criteria_evidence"] = "Synthetic specimen requirements"
        self.assertEqual(dispatch("ug84.acceptance", inputs)["status"], "ACCEPTED")

    def test_opening_reinforcement_geometry(self):
        result = dispatch("ug40.limits", dict(finished_diameter=100, vessel_wall=10, nozzle_inside_radius=50,
                          nozzle_wall=6, reinforcing_height=8, dimension_evidence="Synthetic opening plane"))
        self.assertEqual(result["parallel_each_side"], 100)
        self.assertEqual(result["normal_outside"], 23)

    def test_edition_and_lookup_boundaries(self):
        self.assertEqual(len(SUPPORTED_SELECTORS), 37)
        self.assertNotIn("vessel.evaluate", SUPPORTED_SELECTORS)
        self.assertNotIn("ug84.energy_chart", SUPPORTED_SELECTORS)
        with self.assertRaisesRegex(ValueError, "Unknown selector"):
            dispatch("ug84.energy_chart", {})
        with self.assertRaisesRegex(ValueError, "Only edition 2017"):
            dispatch("ug16.corroded_dimension", {"edition": "2023"})
        with self.assertRaises(TypeError):
            dispatch("ug16.corroded_dimension", [])
