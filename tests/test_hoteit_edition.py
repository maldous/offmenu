import unittest
from unittest.mock import patch

from offmenu.refresh import hoteit
from offmenu.refresh.hoteit import transport
from test_hoteit_html import html, tab
from test_hoteit_jats import simple, wrap, xml
from test_hoteit_transport import R


class ManuscriptEditionTests(unittest.TestCase):
    def read(self, representation, body, **changes):
        options = dict(edition=hoteit.DOI, guard=lambda: None)
        return hoteit.read_tables(representation, body, **(options | changes))

    def test_edition_and_notice_precede_interpretation(self):
        for representation in ("html", "pdf"):
            for notice in (None, b"another representation"):
                with self.assertRaises(ValueError):
                    self.read(representation, b"synthetic", notice=notice)
        with self.assertRaises(ValueError):
            self.read("jats", xml(wrap(simple())), edition="2021")
        held = self.read("jats", xml(wrap(simple()), auth=""))
        self.assertFalse(held["t001"]["cells"])

    def test_conflicting_caption_and_id(self):
        jats = xml(wrap(simple(), meta="<label>Table 2</label>"))
        self.assertFalse(self.read("jats", jats)["t001"]["qualifiedNumericFields"])
        fixture = html(tab().replace("<thead>", "<caption>Table 2.</caption><thead>"))
        notice = b"synthetic notice"
        from hashlib import sha256
        pins = tuple(sha256(value).hexdigest() for value in (fixture, notice))
        with patch.dict(hoteit._RETAINED, html=pins):
            result = self.read("html", fixture, notice=notice)
        self.assertEqual(result["t001"]["disposition"], "held-conflicting-caption")

    def test_hidden_row_does_not_disclose_its_subject(self):
        body = xml(wrap(simple().replace("<tbody><tr>", '<tbody><tr hidden="">')))
        result = self.read("jats", body)["t001"]
        self.assertFalse(result["qualifiedNumericFields"])
        self.assertNotIn("Invented dish", repr(result))

    def test_malformed_headers_rejected_before_body(self):
        for header in (
            ("Content-Disposition", 'attachment; filename="wrong.xml"'),
            ("ETag", "bad\r\nheader"),
            ("Transfer-Encoding", "gzip, chunked"),
            ("Content-Type", "application/xml"),
        ):
            response = R(heads=[header])
            with self.assertRaises(ValueError):
                transport.receive(response, lambda: None)
            self.assertEqual(response.i, 0)
