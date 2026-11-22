"""One fixed manuscript request for an admitted caller with an operation guard."""

import hashlib
import http.client
import re
import ssl

HOST = "journals.plos.org"
PATH = "/plosone/article/file?id=10.1371/journal.pone.0312429&type=manuscript"
CAP = 2 << 20
FILENAME = 'journal.pone.0312429.xml'


def require(ok):
    if not ok:
        raise ValueError("Manuscript response held")


def single_header(response, key):
    values = response.headers.get_all(key, [])
    if not values:
        return None
    require(len(values) == 1)
    value = values[0]
    require(len(value) <= 512 and value.isascii() and value.isprintable())
    return value.strip()


def receive(response, guard):
    guard()
    require(response.status == 200)
    encoding = single_header(response, "Content-Encoding")
    require(encoding is None or encoding.lower() == "identity")
    media = single_header(response, "Content-Type") or ""
    require(re.fullmatch(r'[\w.+-]+/[\w.+-]+(?:\s*;\s*charset=(?:utf-8|"utf-8"))?', media, re.I))
    mime = media.partition(";")[0].strip().lower()
    disposition = single_header(response, "Content-Disposition")
    if disposition is not None:
        require(re.fullmatch(
            r'(?i:attachment);\s*(?i:filename)=(?:' + re.escape(FILENAME)
            + r'|"' + re.escape(FILENAME) + r'")', disposition
        ))
    xml = mime in ("application/xml", "text/xml", "application/jats+xml")
    require(xml or disposition and mime in ("application/octet-stream", "application/download", "text/plain"))
    length = single_header(response, "Content-Length")
    require(length is None or re.fullmatch(r"[1-9][0-9]{0,7}", length) and int(length) <= CAP)
    transfer = single_header(response, "Transfer-Encoding")
    require(transfer is None or transfer.lower() == "chunked" and length is None)
    receipt = {"status": 200, "mediaType": mime, "declaredLength": int(length) if length else None}
    for header, field in (("ETag", "etagHeaderSha256"), ("Last-Modified", "lastModifiedHeaderSha256")):
        value = single_header(response, header)
        receipt[field] = hashlib.sha256(value.encode()).hexdigest() if value else None

    body = bytearray()
    limit = int(length) if length else CAP
    while len(body) < limit:
        guard()
        chunk = response.read(min(65536, limit - len(body)))
        guard()
        if not chunk:
            break
        require(len(body) + len(chunk) <= limit)
        body.extend(chunk)
    require(body and (len(body) == limit if length else len(body) < CAP))
    return bytes(body), receipt


def get(guard):
    """The caller owns single-use admission and reconciliation across invocations."""
    guard()
    connection = http.client.HTTPSConnection(HOST, 443, timeout=18, context=ssl.create_default_context())
    try:
        guard()
        connection.connect()
        connection.auto_open = False
        guard()
        require(connection.sock is not None)
        connection.request("GET", PATH, headers={
            "Accept": "application/xml, text/xml", "Accept-Encoding": "identity", "Connection": "close"
        })
        guard()
        response = connection.getresponse()
        try:
            return receive(response, guard)
        finally:
            response.close()
    finally:
        connection.close()
