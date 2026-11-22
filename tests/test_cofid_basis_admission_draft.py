"""Synthetic contract sketch. Imports no provider or Gold production code."""

from dataclasses import dataclass, replace
from decimal import Decimal
import unittest


# Unit and matrix must travel together. FAME is not edible-food mass.
BASIS_DEFINITIONS = {
    "edible-food-mass": (100, "g", "edible-food"),
    "alcoholic-beverage-volume": (100, "mL", "alcoholic-beverage"),
    "fame-mass": (100, "g", "fatty-acid-methyl-esters"),
}


@dataclass(frozen=True)
class FixtureObservation:
    release: str = "synthetic-2021-shape"
    coordinate: tuple = ("synthetic-sheet", 4, 8)
    component: str = "synthetic-component"
    basis: str = "edible-food-mass"
    source_token: str = "0"
    value: Decimal | None = Decimal("0")
    not_detected_evidence: str | None = None


def validate_fixture(row: FixtureObservation):
    """Sketch an explicit source/basis boundary, not a replacement normalizer."""
    if (row.release != "synthetic-2021-shape" or
            len(row.coordinate) != 3 or row.coordinate[0] != "synthetic-sheet" or
            any(type(i) is not int or i <= 0 for i in row.coordinate[1:]) or
            row.component != "synthetic-component"):
        raise ValueError("only synthetic source fields with exact coordinates")
    try:
        denominator = BASIS_DEFINITIONS[row.basis]
    except KeyError as exc:
        raise ValueError("unresolved denominator basis: hold") from exc
    states = {"Tr": "trace", "N": "present-no-reliable-amount", "": "unknown"}
    if row.source_token == "ND":
        # This fixture does not establish an ND token for any CoFID field.
        # Represent the state only when independently bound source evidence exists.
        if row.not_detected_evidence != "synthetic-verified-method-field":
            raise ValueError("not-detected source evidence is missing: hold")
        state = "not-detected"
    elif row.source_token in states:
        state = states[row.source_token]
    else:
        if not isinstance(row.value, Decimal) or not row.value.is_finite() or row.value < 0:
            raise ValueError("non-numeric or unsupported source token: hold")
        try:
            matches_source = Decimal(row.source_token) == row.value
        except ArithmeticError as exc:
            raise ValueError("unsupported source token: hold") from exc
        if not matches_source:
            raise ValueError("source value disagreement: hold")
        state = "numeric-zero" if row.value == 0 else "numeric"
    if state not in {"numeric", "numeric-zero"} and row.value is not None:
        raise ValueError("qualifier must not become a numeric amount")
    return (row.release, row.coordinate, row.component, denominator, state,
            row.source_token, row.value)


class CoFIDBasisAdmissionDraft(unittest.TestCase):
    def test_same_nutrient_and_unit_still_have_three_conflicting_bases(self):
        rows = [validate_fixture(FixtureObservation(basis=b)) for b in BASIS_DEFINITIONS]
        self.assertEqual(
            [row[3] for row in rows],
            [(100, "g", "edible-food"), (100, "mL", "alcoholic-beverage"),
             (100, "g", "fatty-acid-methyl-esters")],
        )
        self.assertEqual(len({row[3] for row in rows}), 3)
        self.assertNotEqual(rows[0], rows[2])

    def test_trace_unquantified_unknown_not_detected_and_zero_are_distinct(self):
        inputs = (
            ("Tr", None, None), ("N", None, None), ("", None, None),
            ("ND", None, "synthetic-verified-method-field"), ("0", Decimal("0"), None),
        )
        rows = [validate_fixture(FixtureObservation(source_token=t, value=v,
                not_detected_evidence=e)) for t, v, e in inputs]
        self.assertEqual([r[4] for r in rows], [
            "trace", "present-no-reliable-amount", "unknown", "not-detected", "numeric-zero",
        ])
        self.assertEqual([r[5] for r in rows], [i[0] for i in inputs])
        self.assertEqual([r[6] for r in rows], [None, None, None, None, Decimal("0")])

    def test_unverified_basis_source_and_numeric_coercion_are_held(self):
        normal = FixtureObservation()
        held_inputs = (
            replace(normal, basis="g-fatty-acids"),
            replace(normal, basis="unknown"),
            replace(normal, source_token="ND", value=None),
            replace(normal, source_token="Tr", value=Decimal("0")),
            replace(normal, source_token="N", value=Decimal("0")),
            replace(normal, source_token="unknown token", value=Decimal("0")),
            replace(normal, release="historical-supplement"),
        )
        for row in held_inputs:
            with self.subTest(row=row):
                with self.assertRaises(ValueError):
                    validate_fixture(row)
