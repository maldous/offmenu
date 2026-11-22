"""Synthetic BLS 4.0 fibre-method admission specification, not a calculation."""

from dataclasses import dataclass, replace
import unittest


BLS_4 = "BLS-4.0"
PUBLISHER = "Max Rubner-Institut (2025), BLS, version 4.0"
COMPONENT = "FIBHMW"
FAMILY = "high-molecular-weight-fibre"
FIXTURE_COORDS = ("fixture-tab", "fixture-value", "fixture-origin", "fixture-reference")


@dataclass(frozen=True)
class Observation:
    edition: str
    coordinate: tuple
    component: str
    family: str
    origin: str
    reference: str


@dataclass(frozen=True)
class MethodReceipt:
    observation: Observation
    method_id: str
    method_version: str
    applies_to_coordinate: bool
    attribution: str
    operation: str = "fixture-private-coordinate-review"


FORMULA = Observation(BLS_4, FIXTURE_COORDS, COMPONENT, FAMILY,
                      "formula", "fixture-formula-reference")
DIRECT = replace(FORMULA, origin="direct-determination",
                 reference="fixture-direct-reference")
FORMULA_RECEIPT = MethodReceipt(FORMULA, "fixture-formula",
                                "fixture-formula-revision", True, PUBLISHER)
DIRECT_RECEIPT = MethodReceipt(DIRECT, "fixture-direct-method",
                              "fixture-direct-revision", True, PUBLISHER)
TRUSTED_FIXTURE_RECEIPTS = frozenset({FORMULA_RECEIPT, DIRECT_RECEIPT})


def bind_fixture(observation, receipt, target_family=FAMILY,
                 trusted=TRUSTED_FIXTURE_RECEIPTS):
    if (observation.edition, observation.component, observation.family,
            observation.coordinate) != (BLS_4, COMPONENT, FAMILY, FIXTURE_COORDS):
        raise ValueError("hold: exact release, component family and triplet coordinate are required")
    if target_family != FAMILY:
        raise ValueError("hold: cross-family fibre merge is not supported")
    if observation.origin not in {"formula", "direct-determination"} or not observation.reference:
        raise ValueError("hold: source determination is unresolved")
    if (receipt is None or receipt.observation != observation or receipt not in trusted or
            not receipt.method_id or not receipt.method_version or
            receipt.applies_to_coordinate is not True or receipt.attribution != PUBLISHER or
            receipt.operation != "fixture-private-coordinate-review"):
        raise ValueError("hold: missing applicable versioned method or attribution")
    return (BLS_4, COMPONENT, FAMILY, FIXTURE_COORDS, observation.origin,
            observation.reference, receipt.method_id, receipt.method_version,
            receipt.attribution)


class BlsFibreMethodAdmissionDraft(unittest.TestCase):
    def test_formula_and_direct_are_both_explicit_and_not_interchangeable(self):
        formula = bind_fixture(FORMULA, FORMULA_RECEIPT)
        direct = bind_fixture(DIRECT, DIRECT_RECEIPT)
        self.assertEqual(formula[:4], (BLS_4, COMPONENT, FAMILY, FIXTURE_COORDS))
        self.assertEqual(formula[-1], PUBLISHER)
        self.assertEqual(direct[-1], PUBLISHER)
        self.assertEqual(formula[4], "formula")
        self.assertEqual(direct[4], "direct-determination")
        self.assertNotEqual(formula[4:8], direct[4:8])
        with self.assertRaisesRegex(ValueError, "method"):
            bind_fixture(DIRECT, FORMULA_RECEIPT)

    def test_reject_unresolved_unattributed_or_wrong_method_applicability(self):
        rejected = (
            None, replace(FORMULA_RECEIPT, applies_to_coordinate=False),
            replace(FORMULA_RECEIPT, method_version=""),
            replace(FORMULA_RECEIPT, attribution=""),
            replace(FORMULA_RECEIPT, observation=replace(FORMULA, reference="fixture-other")),
            replace(FORMULA_RECEIPT, operation="public-release"),
        )
        for receipt in rejected:
            with self.subTest(receipt=receipt), self.assertRaisesRegex(ValueError, "method"):
                bind_fixture(FORMULA, receipt)
        with self.assertRaisesRegex(ValueError, "determination"):
            bind_fixture(replace(FORMULA, origin="unknown"), FORMULA_RECEIPT)

    def test_reject_legacy_edition_and_total_fibre_alias(self):
        for row in (replace(FORMULA, edition="fixture-older-edition"),
                    replace(FORMULA, family="total-fibre"),
                    replace(FORMULA, coordinate=(*FIXTURE_COORDS[:3], "fixture-other-ref"))):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "exact release"):
                bind_fixture(row, FORMULA_RECEIPT)
        with self.assertRaisesRegex(ValueError, "cross-family"):
            bind_fixture(FORMULA, FORMULA_RECEIPT, target_family="total-fibre")
