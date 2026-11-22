"""Executable fixture-only proposal; no edition files or provider IDs/labels."""

from dataclasses import dataclass, replace
import unittest


CURRENT = "2023-corrected-20260327-main"
HISTORIC = "2015-seventh-revised"
FIXTURE_CODE = "fixture-food-code"
AUTHORITATIVE = "fixture-reviewed-publisher-crosswalk"
GLOSS_PROVENANCE = "fixture-derived-english-gloss"


@dataclass(frozen=True)
class LabelOrigin:
    edition: str
    coordinate: tuple
    preparation: str
    text: str
    code: str = FIXTURE_CODE


CURRENT_RAW = LabelOrigin(CURRENT, ("fixture-main", "fixture-raw", "B4"),
                          "raw", "fixture Japanese label raw")
CURRENT_COOKED = LabelOrigin(CURRENT, ("fixture-main", "fixture-cooked", "B6"),
                             "cooked", "fixture Japanese label cooked")
HISTORIC_RAW = LabelOrigin(HISTORIC, ("fixture-english", "fixture-raw", "D5"),
                           "raw", "fixture historic English label raw")
HISTORIC_COOKED = LabelOrigin(HISTORIC, ("fixture-english", "fixture-cooked", "D7"),
                              "cooked", "fixture historic English label cooked")


@dataclass(frozen=True)
class CitedCrosswalk:
    original: LabelOrigin
    english: LabelOrigin
    authority: str
    attribution: str


@dataclass(frozen=True)
class ReviewedGloss:
    original: LabelOrigin
    english_text: str
    author: str
    reviewer: str
    review_record: str
    attribution: str


# A real workflow needs a trusted, endorsed registry, not just caller strings.
REVIEWED_PAIRS = {
    (CURRENT_RAW, HISTORIC_RAW, AUTHORITATIVE, "fixture credit"),
    (CURRENT_COOKED, HISTORIC_COOKED, AUTHORITATIVE, "fixture credit"),
}
REVIEWED_GLOSSES = {
    (CURRENT_RAW, "fixture derived English wording", "fixture-author", "fixture-reviewer",
     "fixture-independent-review", "fixture credit"),
}


def admit_label(original, evidence, pairs=REVIEWED_PAIRS, glosses=REVIEWED_GLOSSES):
    if original not in (CURRENT_RAW, CURRENT_COOKED):
        raise ValueError("not an exact corrected-release fixture origin")
    if isinstance(evidence, CitedCrosswalk):
        if (evidence.original != original or
                evidence.english.preparation != original.preparation or
                not evidence.attribution or
                (original, evidence.english, evidence.authority, evidence.attribution) not in pairs):
            raise ValueError("hold: cited preparation and coordinate crosswalk absent")
        return ("source-linked-English", evidence.english.text, original,
                evidence.english, evidence.authority, evidence.attribution)
    if isinstance(evidence, ReviewedGloss):
        if (evidence.original != original or not evidence.author or not evidence.reviewer or
                evidence.author == evidence.reviewer or not evidence.attribution or
                (original, evidence.english_text, evidence.author, evidence.reviewer,
                 evidence.review_record, evidence.attribution) not in glosses):
            raise ValueError("hold: independently reviewed attributed gloss absent")
        return (GLOSS_PROVENANCE, evidence.english_text, original,
                evidence.reviewer, evidence.review_record, evidence.attribution)
    return ("source-language-fallback", original.text, original)


class MextEnglishCrosswalkDraft(unittest.TestCase):
    def test_hits_on_same_food_code_cannot_cross_preparation(self):
        self.assertEqual(CURRENT_RAW.code, HISTORIC_COOKED.code)
        lookalike = CitedCrosswalk(CURRENT_RAW, HISTORIC_COOKED,
                                   AUTHORITATIVE, "fixture credit")
        with self.assertRaisesRegex(ValueError, "crosswalk"):
            admit_label(CURRENT_RAW, lookalike)
        self.assertEqual(admit_label(CURRENT_RAW, HISTORIC_RAW),
                         ("source-language-fallback", CURRENT_RAW.text, CURRENT_RAW))

    def test_citation_must_bind_both_exact_coordinates_preparation_and_edition(self):
        cited = CitedCrosswalk(CURRENT_RAW, HISTORIC_RAW, AUTHORITATIVE, "fixture credit")
        accepted = admit_label(CURRENT_RAW, cited)
        self.assertEqual(accepted[2:4], (CURRENT_RAW, HISTORIC_RAW))
        self.assertEqual(accepted[4:], (AUTHORITATIVE, "fixture credit"))
        rejected = (
            replace(cited, english=replace(HISTORIC_RAW, coordinate=("fixture", "fixture", "D8"))),
            replace(cited, english=replace(HISTORIC_RAW, edition="fixture-other-edition")),
            replace(cited, original=CURRENT_COOKED),
            replace(cited, authority="fixture-uncited"),
            replace(cited, attribution=""),
            replace(cited, attribution="fixture wrong credit"),
        )
        for row in rejected:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "crosswalk"):
                admit_label(CURRENT_RAW, row)

    def test_reviewed_derived_gloss_keeps_source_and_cannot_pose_as_publisher_label(self):
        gloss = ReviewedGloss(CURRENT_RAW, "fixture derived English wording", "fixture-author",
                              "fixture-reviewer", "fixture-independent-review", "fixture credit")
        approved = admit_label(CURRENT_RAW, gloss)
        self.assertEqual(approved[0], GLOSS_PROVENANCE)
        self.assertEqual(approved[2], CURRENT_RAW)
        self.assertIn("fixture credit", approved)
        rejected = (
            replace(gloss, reviewer=gloss.author),
            replace(gloss, reviewer="fixture not bound to receipt"),
            replace(gloss, attribution="fixture wrong credit"),
            replace(gloss, review_record="fixture-less-than-independent"),
            replace(gloss, attribution=""),
            replace(gloss, original=CURRENT_COOKED),
        )
        for row in rejected:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "reviewed"):
                admit_label(CURRENT_RAW, row)
