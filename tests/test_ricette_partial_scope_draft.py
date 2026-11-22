"""Synthetic equality/rights claim guard; no recipe or archived data access."""

from dataclasses import dataclass, replace
import unittest


VARIANT = "fixture-english-variant"
EDITION = "fixture-licence-edition"
DESTINATION = "fixture-private-destination"
FIELDS = ("title", *(f"direction:{i}" for i in range(1, 14)))


@dataclass(frozen=True)
class Witness:
    edition: str = EDITION
    variant: str = VARIANT
    language: str = "en"
    fields: tuple = FIELDS
    asset: str = "fixture-asset-digest"
    receipt: str = "fixture-field-equality-receipt"


@dataclass(frozen=True)
class Grant:
    kind: str = "unissued-template"
    edition: str = EDITION
    variant: str = VARIANT
    language: str = "en"
    fields: tuple = FIELDS
    asset: str = "fixture-asset-digest"
    operation: str = "fixture-private-validation"
    destination: str = DESTINATION


SELECTED_WITNESS = Witness()
SELECTED_GRANT = Grant(kind="fixture-issued-by-owner")
COVERED_SCOPE = frozenset({("fixture-depositor", EDITION, VARIANT, "en", f) for f in FIELDS})


def classify_fixture(witness, claim="partial-role", *, principal="fixture-depositor"):
    if witness != SELECTED_WITNESS:
        raise ValueError("only the exact language/variant/edition/equality scope is supported")
    if claim != "partial-role":
        raise ValueError("partial evidence cannot certify a complete recipe or yield")
    if any((principal, witness.edition, witness.variant, witness.language, f) not in COVERED_SCOPE
           for f in witness.fields):
        raise ValueError("covered contribution cannot establish another creator's rights")
    return {"kind": "partial-title-directions", "ingredient_fields": (),
            "yield": None, "language": witness.language, "variant": witness.variant,
            "fields": witness.fields, "rights_principal": principal,
            "publisher_creator_verified": False}


def plan_private_fixture(witness, grant, destination, *, approved_grants):
    partial = classify_fixture(witness)
    if (grant is None or grant.kind != "fixture-issued-by-owner" or
            grant not in approved_grants or grant.operation != "fixture-private-validation" or
            grant.destination != destination or destination != DESTINATION or
            (grant.edition, grant.variant, grant.language, grant.fields, grant.asset) !=
            (witness.edition, witness.variant, witness.language, witness.fields, witness.asset)):
        raise ValueError("exact issued private grant and destination are required")
    return (grant.operation, destination, partial["fields"])


class RicettePartialScopeDraft(unittest.TestCase):
    def test_partial_title_and_thirteen_directions_prove_no_recipe_or_yield(self):
        partial = classify_fixture(SELECTED_WITNESS)
        self.assertEqual(partial["fields"], FIELDS)
        self.assertEqual(len(partial["fields"]), 14)
        self.assertEqual(partial["ingredient_fields"], ())
        self.assertIsNone(partial["yield"])
        for claim in ("full-recipe", "yield"):
            with self.subTest(claim=claim), self.assertRaisesRegex(ValueError, "partial"):
                classify_fixture(SELECTED_WITNESS, claim)

    def test_cannot_expand_variant_language_order_or_covered_creator(self):
        for witness in (replace(SELECTED_WITNESS, language="it"),
                        replace(SELECTED_WITNESS, variant="fixture-other"),
                        replace(SELECTED_WITNESS, fields=FIELDS + ("ingredient:1",)),
                        replace(SELECTED_WITNESS, fields=(FIELDS[0], *reversed(FIELDS[1:])))):
            with self.subTest(witness=witness), self.assertRaisesRegex(ValueError, "exact"):
                classify_fixture(witness)
        with self.assertRaisesRegex(ValueError, "creator"):
            classify_fixture(SELECTED_WITNESS, principal="fixture-unverified-original-creator")

    def test_unissued_template_or_wrong_destination_cannot_even_plan_private_transfer(self):
        trust = frozenset({SELECTED_GRANT})
        self.assertEqual(plan_private_fixture(SELECTED_WITNESS, SELECTED_GRANT, DESTINATION,
                                              approved_grants=trust)[2], FIELDS)
        for grant, destination, approved in ((None, DESTINATION, trust),
                (Grant(), DESTINATION, trust), (SELECTED_GRANT, "fixture-public", trust),
                (SELECTED_GRANT, DESTINATION, frozenset()),
                (replace(SELECTED_GRANT, fields=FIELDS + ("yield",)), DESTINATION, trust)):
            with self.subTest(grant=grant, destination=destination), self.assertRaisesRegex(ValueError, "grant"):
                plan_private_fixture(SELECTED_WITNESS, grant, destination, approved_grants=approved)
