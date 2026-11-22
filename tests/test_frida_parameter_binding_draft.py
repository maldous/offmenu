"""Synthetic acceptance sketch; no provider file, production app or Gold access."""

from dataclasses import dataclass, replace
import unittest


V8 = "10.11583/DTU.29500682.v8"
FIXTURE_FOOD = "fixture-food"
FIXTURE_PARAMS = ("fixture-per-mass", "fixture-percent")
PER_FOOD = ("g", 100, "g", "edible-food")
PER_PROFILE = ("g", 100, "g", "fixture-fatty-acid-profile")


@dataclass(frozen=True)
class Parameter:
    accession: str
    parameter_id: str
    basis: tuple | None
    source_reference: str | None


@dataclass(frozen=True)
class NormalisedRow:
    accession: str = V8
    food_id: str = FIXTURE_FOOD
    parameter_id: str = FIXTURE_PARAMS[0]
    source_reference: str = "fixture-reference"
    field: tuple = ("Data_Normalised", 2, "fixture-quantity")
    recorded_basis: tuple = PER_FOOD


def bind_fixture(row, foods, parameters, permission, consumer="fixture-private-validator"):
    """Model the exact join, never infer meaning from an identifier or formatting."""
    if (row.accession != V8 or row.food_id != FIXTURE_FOOD or
            row.parameter_id not in FIXTURE_PARAMS or consumer != "fixture-private-validator"):
        raise ValueError("wrong edition, non-fixture identity or unauthorized consumer")
    if foods.count((row.accession, row.food_id)) != 1:
        raise ValueError("ambiguous or missing FoodID")
    matches = [p for p in parameters if (p.accession, p.parameter_id) ==
               (row.accession, row.parameter_id)]
    if len(matches) != 1:
        raise ValueError("ambiguous or missing ParameterID")
    parameter = matches[0]
    if parameter.basis not in (PER_FOOD, PER_PROFILE) or parameter.basis != row.recorded_basis:
        raise ValueError("unreconciled measurement basis")
    if (not parameter.source_reference or parameter.source_reference != row.source_reference or
            row.source_reference != "fixture-reference"):
        raise ValueError("unresolved edition-specific source reference")
    grant = (row.accession, row.food_id, row.parameter_id, row.field, row.source_reference, consumer)
    if permission != {grant}:
        raise ValueError("exact field, purpose and source permission absent")
    return (row.accession, row.food_id, parameter.parameter_id, row.field,
            parameter.source_reference, parameter.basis)


FOODS = [(V8, FIXTURE_FOOD)]
PARAMETERS = [
    Parameter(V8, FIXTURE_PARAMS[0], PER_FOOD, "fixture-reference"),
    Parameter(V8, FIXTURE_PARAMS[1], PER_PROFILE, "fixture-reference"),
]


def allowed(row):
    return {(row.accession, row.food_id, row.parameter_id, row.field,
             row.source_reference, "fixture-private-validator")}


class FridaParameterBindingDraft(unittest.TestCase):
    def check(self, row, foods=FOODS, parameters=PARAMETERS):
        return bind_fixture(row, foods, parameters, allowed(row))

    def test_exact_v8_food_and_parameter_join_preserves_its_denominator(self):
        mass = NormalisedRow()
        percent = replace(mass, parameter_id=FIXTURE_PARAMS[1], recorded_basis=PER_PROFILE)
        self.assertNotEqual(self.check(mass)[-1], self.check(percent)[-1])
        self.assertEqual(self.check(mass), (V8, FIXTURE_FOOD, FIXTURE_PARAMS[0],
                         mass.field, mass.source_reference, PER_FOOD))

    def test_transposed_profile_relative_and_per_100g_food_are_held(self):
        for row in (NormalisedRow(recorded_basis=PER_PROFILE),
                    NormalisedRow(parameter_id=FIXTURE_PARAMS[1]),
                    NormalisedRow(recorded_basis=None)):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "basis"):
                self.check(row)
        with self.assertRaisesRegex(ValueError, "basis"):
            self.check(NormalisedRow(), parameters=[replace(PARAMETERS[0], basis=None)])

    def test_repeated_parameter_and_cross_edition_rows_are_held(self):
        row = NormalisedRow()
        duplicate = replace(PARAMETERS[0], basis=PER_PROFILE)
        with self.assertRaisesRegex(ValueError, "ParameterID"):
            self.check(row, parameters=[*PARAMETERS, duplicate])
        with self.assertRaisesRegex(ValueError, "ParameterID"):
            self.check(row, parameters=[replace(PARAMETERS[0], accession="synthetic-older")])
        with self.assertRaisesRegex(ValueError, "FoodID"):
            self.check(row, foods=[*FOODS, *FOODS])
        with self.assertRaisesRegex(ValueError, "edition"):
            self.check(replace(row, accession="synthetic-older"))

    def test_matching_numbers_do_not_substitute_for_source_or_field_authority(self):
        row = NormalisedRow()
        with self.assertRaisesRegex(ValueError, "source reference"):
            self.check(row, parameters=[replace(PARAMETERS[0], source_reference=None)])
        with self.assertRaisesRegex(ValueError, "permission"):
            bind_fixture(row, FOODS, PARAMETERS, allowed(replace(row, field=("wrong", 2, "fixture-quantity"))))
        with self.assertRaisesRegex(ValueError, "consumer"):
            bind_fixture(row, FOODS, PARAMETERS, allowed(row), "public")
        self.assertEqual(self.check(row)[-2], "fixture-reference")
