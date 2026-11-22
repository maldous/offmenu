"""Synthetic exact read/write contract. No WFP dataset or FX calculation."""

from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class PriceKey:
    release: str = "fixture-release"
    market: str = "fixture-market"
    commodity: str = "fixture-commodity"
    date: str = "fixture-date-one"
    unit: str = "fixture-kg"
    currency: str = "fixture-local-currency"
    amount_role: str = "local-listed"
    flag: str = "actual"
    price_type: str = "retail"


@dataclass(frozen=True)
class SourceRow:
    key: PriceKey
    field: str
    literal: str = "7.00"


KEY = PriceKey()
MARKETS = frozenset({(KEY.release, KEY.market)})
CONTROL_ROWS = [SourceRow(KEY, "fixture-file:line-one:price"),
                SourceRow(KEY, "fixture-file:line-two:price")]
DESTINATION = "fixture-in-memory-only"
PURPOSE = "fixture-private-derived-admission"


def permit(rows, purpose=PURPOSE, destination=DESTINATION):
    return frozenset((row.key, row.field, purpose, destination) for row in rows)


def compare_fixture(expected, rows, write_key, *, grants, markets, sink,
                    purpose=PURPOSE, destination=DESTINATION):
    """Only proves a fixture match; never computes, converts or publishes prices."""
    if (purpose, destination) != (PURPOSE, DESTINATION):
        raise ValueError("unbound operation or destination")
    if (expected != KEY or expected.amount_role != "local-listed" or
            expected.flag != "actual"):
        raise ValueError("expected actual local-listed context is not qualified")
    if len(rows) != 2 or rows[0].field == rows[1].field:
        raise ValueError("two individually bound source occurrences required")
    for row in rows:
        if (row.key.release, row.key.market) not in markets:
            raise ValueError("unknown market in the declared release")
        if row.key != expected:
            raise ValueError("incompatible source tuple")
        if (row.key, row.field, purpose, destination) not in grants:
            raise ValueError("missing exact field permission")
    if write_key != expected or (write_key.release, write_key.market) not in markets:
        raise ValueError("incompatible destination tuple")
    sink((write_key, tuple(row.field for row in rows),
          tuple(row.literal for row in rows)))


class WfpDerivedPriceBindingDraft(unittest.TestCase):
    def run_case(self, rows=CONTROL_ROWS, key=KEY, *, grants=None, destination=DESTINATION):
        rows_written = []
        compare_fixture(KEY, rows, key, grants=permit(rows) if grants is None else grants,
                        markets=MARKETS, destination=destination, sink=rows_written.append)
        return rows_written

    def rejects_without_writes(self, reason, rows=CONTROL_ROWS, key=KEY, *,
                              grants=None, destination=DESTINATION):
        rows_written = []
        with self.assertRaisesRegex(ValueError, reason):
            compare_fixture(KEY, rows, key, grants=permit(rows) if grants is None else grants,
                            markets=MARKETS, destination=destination, sink=rows_written.append)
        self.assertEqual(rows_written, [])

    def test_local_actual_control_with_exact_binding_writes_once_to_memory(self):
        [record] = self.run_case()
        self.assertEqual(record, (KEY, tuple(row.field for row in CONTROL_ROWS), ("7.00", "7.00")))

    def test_same_numeric_literal_does_not_match_amount_role_currency_flag_or_price_type(self):
        for change in ({"amount_role": "source-reported-USD", "currency": "fixture-USD"},
                       {"amount_role": "source-reported-USD"},
                       {"flag": "aggregate"}, {"flag": "modelled"},
                       {"price_type": "wholesale"}, {"currency": "fixture-other-currency"}):
            row = replace(CONTROL_ROWS[1], key=replace(KEY, **change))
            self.assertEqual(row.literal, CONTROL_ROWS[0].literal)
            with self.subTest(change=change):
                self.rejects_without_writes("incompatible source tuple", [CONTROL_ROWS[0], row])

    def test_unknown_market_conflicting_unit_or_time_and_commodity_write_nothing(self):
        variants = (
            ({"market": "fixture-unknown-market"}, "unknown market"),
            ({"release": "fixture-other-release"}, "unknown market"),
            ({"unit": "fixture-litre"}, "incompatible source tuple"),
            ({"date": "fixture-date-two"}, "incompatible source tuple"),
            ({"commodity": "fixture-other-commodity"}, "incompatible source tuple"),
        )
        for change, reason in variants:
            row = replace(CONTROL_ROWS[1], key=replace(KEY, **change))
            with self.subTest(change=change):
                self.rejects_without_writes(reason, [CONTROL_ROWS[0], row])

    def test_read_permission_and_output_context_are_checked_independently(self):
        self.rejects_without_writes("permission", grants=permit(CONTROL_ROWS[:1]))
        self.rejects_without_writes("destination tuple", key=replace(KEY, flag="aggregate"))
        self.rejects_without_writes("destination tuple", key=replace(KEY, unit="fixture-litre"))
        self.rejects_without_writes("operation or destination", destination="fixture-unapproved")
