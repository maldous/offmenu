"""Private, in-memory readers for the 2024 Lebanese University manuscript."""

from hashlib import sha256
from io import BytesIO

from . import _html, _jats, _pdf

DOI = _jats.DOI
# Each retained representation has its own reviewed notice/scope document.
_RETAINED = {
    "html": (
        "ebad0e6e3ea8af46546315f67a9de1517f1a897fc49b5e1609e9d1d87607ddba",
        "268a30b3cda4be05a2c2579747d3a1beee19385a73dd199f769acec04ff2f629",
    ),
    "pdf": (
        "6d59666920453ba06b38ae97360a3d5e9ab42c44a556fd4cf41eacb72ad94ec7",
        "9254b4514a3395552239079d04f063ed8b562ce4c8ea8b258ed31dd78711ebd9",
    ),
}


def read_tables(representation, body, *, edition, guard, notice=None):
    """Read an already-admitted representation. The owner supplies the operation guard.

    HTML and PDF require their matching retained documentary input. JATS
    carries its own article notice and table-specific rights evidence.
    """
    guard()
    if edition != DOI or not isinstance(body, bytes):
        raise ValueError("Selected manuscript edition required")
    if representation == "jats":
        return _jats.capture(body, edition, guard)
    if representation not in _RETAINED or not isinstance(notice, bytes):
        raise ValueError("Selected representation and notice required")
    digest = sha256(body).hexdigest()
    if (digest, sha256(notice).hexdigest()) != _RETAINED[representation]:
        raise ValueError("Representation or notice differs from selected edition")
    guard()
    if representation == "html":
        return _html.capture(body, edition, guard)

    import pdfplumber

    with pdfplumber.open(BytesIO(body)) as document:
        return _pdf.capture(document, digest, guard)
