"""Pure bounded reader of two publisher HTML table identities. No I/O, fetch, authority or crosswalk."""
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qsl, urljoin
import hashlib
from decimal import Decimal
import json
import re
import unicodedata
DOI = '10.1371/journal.pone.0312429'
BASE = 'https://journals.plos.org/plosone/'
ROLES = ('t001', 't002')
SCHEMA = 'offmenu.hoteit-html-native-table-role/1'
VOID = frozenset('area base br col embed hr img input link meta param source track wbr'.split())
INERT = frozenset('script style template noscript textarea title svg iframe object form nav footer aside'.split())
GROUP = frozenset(('table-wrap', 'table-wrap-group', 'table', 'figure', 'fig', 'figure-wrap'))
INLINE = frozenset(('span', 'b', 'em', 'i', 'strong', 'small', 'p', 'br', 'sub'))
CAPS = (512 * 1024, 36000, 128, 16, 800, 10000, 48, 8192)
H = lambda a: hashlib.sha256(a).hexdigest()

def need(ok):
    if not ok:
        raise ValueError('bounded-native-html-refused')

def eqrole(val):
    for r in ROLES:
        if val in (DOI + '.' + r, DOI.split('journal.')[1] + '.' + r):
            return r
    return None

class Node:
    __slots__ = ('tag', 'attrs', 'parent', 'kids', 'items', 'where', 'bad', 'closed')

    def __init__(self, tag, attrs, parent, where):
        self.tag, self.attrs, self.parent, self.where = (tag, dict(attrs), parent, list(where))
        self.kids = []
        self.items = []
        self.bad = len(attrs) != len(self.attrs)
        self.closed = tag in VOID

    def lineage(self):
        p = self
        while p is not None:
            yield p
            p = p.parent

    def walk(self):
        pending = [self]
        while pending:
            p = pending.pop()
            yield p
            pending.extend(reversed(p.kids))

    def hidden(self):
        for p in self.lineage():
            a = p.attrs
            if p.tag in INERT or 'hidden' in a or 'inert' in a or (str(a.get('aria-hidden', '')).lower() == 'true'):
                return True
            if re.search('(?:display\\s*:\\s*none|visibility\\s*:\\s*(?:hidden|collapse)|opacity\\s*:\\s*0(?:\\D|$))', a.get('style') or '', re.I):
                return True
            if set((a.get('class') or '').lower().split()) & {'hidden', 'visually-hidden', 'sr-only', 'display-none'}:
                return True
        return False

class Paper(HTMLParser):

    def __init__(self, guard):
        super().__init__(convert_charrefs=True)
        self.guard = guard
        self.root = Node('#document', [], None, (0, 0))
        self.stack = [self.root]
        self.all = []
        self.textSize = 0

    def handle_starttag(self, tag, attrs):
        need(len(self.all) < CAPS[1] and len(self.stack) < CAPS[2] and (len(attrs) <= 96))
        if len(self.all) % 128 == 0:
            self.guard()
        node = Node(tag, attrs, self.stack[-1], self.getpos())
        self.all.append(node)
        self.stack[-1].kids.append(node)
        self.stack[-1].items.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                for p in self.stack[i + 1:]:
                    p.bad = True
                self.stack[i].closed = True
                self.stack = self.stack[:i]
                return
        if tag in ('td', 'th', 'tr', 'table') and any((p.tag == 'table' for p in self.stack)):
            next((p for p in reversed(self.stack) if p.tag == 'table')).bad = True

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, s):
        self.stack[-1].items.append(s)

    def finish(self):
        self.close()
        for p in self.stack[1:]:
            p.bad = True

def textof(n, limit=CAPS[7]):
    parts = []

    def collect(p):
        for x in p.items:
            if isinstance(x, str):
                parts.append(x)
            elif x.tag == 'br':
                parts.append('\n')
            elif x.tag not in INERT:
                collect(x)
    collect(n)
    s = ''.join(parts)
    need(len(s.encode()) <= limit)
    return s

def words(s):
    return ' '.join(s.split())

def norm(s):
    return words(unicodedata.normalize('NFC', s)).lower().replace('μ', 'µ')

def physical_mark(p):
    return {v for k, v in p.attrs.items() if k in ('id', 'name') and type(v) is str and re.fullmatch('(?:10[.]1371/journal[.])?pone[.]\\d+[.][stfg]\\d{3}', v, re.I)}

def group(p):
    return p.tag in ('figure', 'table') or (p.tag in ('div', 'section') and bool(set((p.attrs.get('class') or '').lower().split()) & GROUP))

def unpack(raw):
    if type(raw) is not str or not 0 < len(raw) <= 2048 or raw != raw.strip() or re.search('[\\x00-\\x20\\x7f\\\\]', raw) or raw.startswith('//'):
        return None
    try:
        u = urlsplit(urljoin(BASE, raw))
        pairs = parse_qsl(u.query, strict_parsing=True, max_num_fields=4)
        if u.scheme != 'https' or u.netloc != 'journals.plos.org' or u.fragment or (len(dict(pairs)) != len(pairs)):
            return None
        return (u.path, dict(pairs))
    except (ValueError, UnicodeError):
        return None

def valid_article(doc):
    heads = [p for p in doc.all if p.tag == 'head' and p.parent.tag == 'html']
    if len(heads) != 1 or any((p.tag == 'base' for p in doc.all)):
        return False
    aff = []
    for p in heads[0].kids:
        a = p.attrs
        if p.tag == 'meta' and (a.get('name') or '').lower() in ('citation_doi', 'dc.identifier', 'dc.identifier.doi'):
            value = a.get('content') or ''
            if (a.get('name') or '').lower() == 'dc.identifier' and (not re.match('^(?:10\\.|doi:|https://doi\\.org/)', value, re.I)):
                continue
            aff.append(not p.bad and value in (DOI, 'doi:' + DOI, 'https://doi.org/' + DOI))
        if p.tag == 'link' and 'canonical' in (a.get('rel') or '').lower().split():
            aff.append(not p.bad and unpack(a.get('href')) == ('/plosone/article', {'id': DOI}))
    return bool(aff) and all(aff)

def artifact(node, role):
    if node.tag not in ('a', 'img') or node.bad or node.hidden():
        return None
    which = 'href' if node.tag == 'a' else 'src'
    u = unpack(node.attrs.get(which))
    if not u:
        return None
    path, q = u
    target = DOI + '.' + role
    if q.get('id') != target:
        return None
    allowed = {'/plosone/article/figure': ('publisher-figure-page', {'id'}, ()), '/plosone/article/figure/image': ('publisher-figure-image', {'id', 'size'}, ('small', 'medium', 'large', 'original', 'inline')), '/plosone/article/file': ('publisher-declared-table-download', {'id', 'type'}, ('original', 'supplementary')), '/plosone/article/figure/table': ('publisher-table-representation', {'id'}, ())}
    x = allowed.get(path)
    if not x:
        return None
    kind, fields, choices = x
    if not set(q) <= fields or ('size' in q and q['size'] not in choices) or ('type' in q and q['type'] not in choices):
        return None
    if node.tag == 'img' and kind != 'publisher-figure-image':
        return None
    return {'kind': kind, 'element': node.tag, 'attribute': which, 'startLineColumn': node.where, 'publisherPath': path, 'parameters': q, 'retrieved': False}
NOTICE = re.compile('©|copyright|courtesy of|reproduced (?:from|with)|used with permission|adapted from|\\bsource\\s*:', re.I)

def has_notice(root):
    # A single publisher warning may be formatted across inline text runs.
    if NOTICE.search(textof(root, CAPS[0])):
        return True
    # Notice may be on a caption or text/title attribute rather than in a table body.
    for p in root.walk():
        if p.tag in INERT:
            continue
        if any((NOTICE.search(v) for k, v in p.attrs.items() if k in ('title', 'alt', 'aria-label') and isinstance(v, str))):
            return True
        if any((isinstance(i, str) and NOTICE.search(i) for i in p.items)):
            return True
    return False

def stable_table_text(c):
    return all((p is c or p.tag in INLINE for p in c.walk())) and all((not p.bad and p.closed and (not p.hidden()) for p in c.walk()))

def span1(n):
    return all((k not in n.attrs or n.attrs[k] == '1' for k in ('rowspan', 'colspan')))

def clean_subject(s):
    n = norm(s)
    return bool(n and (not re.fullmatch('[0-9.,]+\\s*[a-zµ%]*', n)) and any((x.isalpha() for x in n)) and (not re.match('^(?:mean|median|average|summary|standard deviation|range|total)\\b', n)) and (n not in ('n/a', 'na', 'unknown', 'not available', 'not reported', 'not applicable', 'not analyzed', 'not analysed', 'not determined', 'not detected', 'not measured', 'unspecified', 'unavailable', 'no data', 'no value', 'data not available', 'not specified', 'missing', 'mean', 'average', 'total', 'range', 'none', 'nd', 'nr')))
subjects = frozenset(('dish', 'dishes', 'dish name', 'name of dish', 'traditional dish', 'traditional dishes', 'name of traditional dish', 'composite dish', 'composite dishes', 'sweet name', 'name of sweet', 'arabic sweets', 'arabic sweet', 'name of arabic sweet', 'food name', 'food', 'food item'))
mheader = re.compile('(?i:(fiber|fibre|dietary fiber|dietary fibre|total dietary fiber|total dietary fibre|total fiber|total fibre|vitamin [ace]))\\s+\\(\\s*(g|mg|µg|μg)\\s*(?:/| per )\\s*(100\\s*g|100\\s*(?:ml|mL)|serving)\\s*\\)$')

def met(s):
    # The words may use title case; SI numerator and denominator symbols must
    # not be case-folded (especially Mg versus mg).
    m = mheader.fullmatch(words(unicodedata.normalize('NFC', s)))
    if not m:
        return None
    nutrient, unit, base = m.groups()
    nutrient = nutrient.lower()
    base = '100 g' if re.fullmatch('100\\s*g', base) else 'serving' if base == 'serving' else '100 mL'
    return ('fiber' if 'fib' in nutrient else nutrient.replace(' ', '-'), unit.replace('μ', 'µ'), base)

def numeric(s):
    s = s.strip()
    if not s:
        return 'empty-not-zero'
    if re.fullmatch('[0-9]{1,8}(?:\\.[0-9]{1,8})?', s):
        return 'reported-number' if any((ch in '123456789' for ch in s)) else 'explicit-zero'
    if re.fullmatch('(?:[<>≤≥]|[<>]=)\\s*[0-9]+(?:\\.[0-9]+)?', s):
        return 'bound-not-point'
    if s.casefold() in ('tr', 'tr.', 'trace'):
        return 'trace-not-zero'
    return 'other-documentary'

def base_result(role, sha):
    return {'schema': SCHEMA, 'expectedArticleDOI': DOI, 'articleDOI': None, 'articleIdentityVerified': False, 'tableRole': role, 'htmlSha256': sha, 'disposition': 'held-article-identity', 'physicalRows': 0, 'physicalCells': 0, 'geometryAssessed': False, 'qualifiedNumericFields': 0, 'cells': [], 'publisherRepresentations': [], 'otherLinksHeld': 0, 'crossTableLinks': 0, 'canonicalFoods': 0, 'ingredientLinks': 0, 'verifiedServings': 0, 'public': False}

def nearest(p, tag):
    return next((x for x in p.lineage() if x.tag == tag), None)

def project(out, root, table, guard):
    rows = [p for p in table.walk() if p.tag == 'tr' and nearest(p, 'table') is table]
    actual = [p for p in table.walk() if p.tag in ('th', 'td') and nearest(p, 'table') is table]
    need(len(rows) <= CAPS[4] and len(actual) <= CAPS[5])
    out.update(physicalRows=len(rows), physicalCells=len(actual), geometryAssessed=True)
    if has_notice(root):
        out['disposition'] = 'held-source-notice'
        return
    if any((x.tag == 'table' and x is not table for x in table.walk())):
        out['disposition'] = 'held-nested-table'
        return
    containers = ('thead', 'tbody', 'tfoot')
    direct = lambda row: row.parent is table or (row.parent.tag in containers and row.parent.parent is table)
    rc = {r: [c for c in r.kids if c.tag in ('th', 'td')] for r in rows}
    w = len(rc[rows[0]]) if rows else 0
    if not (rows and 0 < w <= CAPS[6] and all((direct(r) and len(rc[r]) == w and (not r.hidden()) and (not r.bad) and r.closed for r in rows)) and (sum(map(len, rc.values())) == len(actual)) and all((not c.bad and c.closed and span1(c) and (not c.hidden()) for c in actual)) and all((not x.bad and x.closed for x in table.walk() if x.tag in containers + ('table',)))):
        out['disposition'] = 'held-ambiguous-physical-grid'
        return
    if any((c.attrs.get('headers') or (c.attrs.get('scope') not in (None, 'col') if c.tag == 'th' else 'scope' in c.attrs) for c in actual)):
        out['disposition'] = 'held-explicit-complex-header-association'
        return
    # Only one direct, complete column-header row. No reference inherited through
    # a second heading, td header guess, footer/total, repeated label, or merged cell.
    first = rc[rows[0]]
    headers = [textof(c) if stable_table_text(c) else '' for c in first]
    hdr = all((c.tag == 'th' for c in first)) and len(set(map(norm, headers))) == len(headers) and all((norm(x) for x in headers))
    headerSection = rows[0].parent
    cleanHeader = hdr and headerSection.tag in ('thead', 'table', 'tbody')
    idx = [i for i, h in enumerate(headers) if norm(h) in subjects]
    mapped = [met(h) for h in headers]
    if len([m for m in mapped if m]) != len({m for m in mapped if m}):
        cleanHeader = False
    # Conflicting caption-level declarations are negative evidence only. They
    # never supply a missing numerator, denominator or subject to a column.
    captions = [p for p in root.walk() if (p.tag in ('figcaption', 'caption') or set((p.attrs.get('class') or '').split()) & {'caption', 'figcaption', 'table-caption'}) and (not p.hidden())]
    for caption in captions:
        label = re.match('^Table\\s+(\\d+)\\b', words(textof(caption)), re.I)
        if label and out['tableRole'] != f't{int(label[1]):03d}':
            out['disposition'] = 'held-conflicting-caption'
            return
    other_basis = any((re.search('(?i)(?:per|/)\\s*(?:100\\s*m[lL]\\b|(?:one |1 )?serving\\b)|\\bpercent(?:age)? (?:of )?daily value|%\\s*(?:DV|daily)', textof(p)) for p in captions))
    explicit_role = norm(headers[idx[0]]) if len(idx) == 1 else ''
    role_conflict = out['tableRole'] == 't001' and 'sweet' in explicit_role or (out['tableRole'] == 't002' and 'dish' in explicit_role)
    active = cleanHeader and len(idx) == 1 and (not other_basis) and (not role_conflict)
    if role_conflict:
        out['heldExplicitSubjectRoleConflict'] = True
    if other_basis:
        out['captionBasisConflictHeld'] = True
    for ri, r in enumerate(rows, 1):
        guard()
        cells = rc[r]
        native = [textof(c) if stable_table_text(c) else None for c in cells]
        if ri > 1 and (any((c.tag != 'td' for c in cells)) or r.parent.tag in ('thead', 'tfoot')):
            active = False
        # A literal heading reintroduced in a td row must not be treated as a new dish.
        if ri > 1 and active and (native[idx[0]] is not None) and (norm(native[idx[0]]) in subjects):
            active = False
        qualified_subject = ri > 1 and active and (native[idx[0]] is not None) and clean_subject(native[idx[0]])
        for ci, (c, tx) in enumerate(zip(cells, native), 1):
            coord = [ri, ci]
            item = {'rowColumn': coord, 'sourceStartLineColumn': c.where, 'cellTag': c.tag, 'state': 'private-native-text' if tx is not None else 'held-cell-markup'}
            if tx is not None:
                item.update(nativeText=tx, decodedTextSha256=H(tx.encode()))
                if ri > 1 and mapped[ci - 1] and qualified_subject and (ci - 1 != idx[0]):
                    nut, unit, basis = mapped[ci - 1]
                    s = numeric(tx)
                    item['state'] = s
                    if basis != '100 g':
                        item['state'] = 'held-per-serving' if basis == 'serving' else 'held-per-100ml'
                    elif s in ('reported-number', 'explicit-zero') and Decimal(tx.strip()) > {'g': 100, 'mg': 100000, 'µg': 100000000}[unit]:
                        item['state'] = 'held-impossible-mass-against-declared-food-basis'
                    elif s in ('reported-number', 'explicit-zero'):
                        item['observation'] = {'sourceState': s, 'nativeNumber': tx.strip(), 'sourceNutrient': nut, 'numeratorUnit': unit, 'basis': '100-g-as-headed', 'subjectCell': [ri, idx[0] + 1], 'headerCell': [1, ci], 'subjectHeaderCell': [1, idx[0] + 1], 'nativeHeaderSha256': H(headers[ci - 1].encode()), 'subjectLexemeSha256': H(native[idx[0]].encode())}
                        out['qualifiedNumericFields'] += 1
            out['cells'].append(item)
    out['disposition'] = 'private-native-table-some-source-quantities' if out['qualifiedNumericFields'] else 'private-native-table-no-qualified-quantity'

def capture(html_bytes, expected_article_doi, guard):
    """A fixed-scope in-memory helper. The caller authenticates input, rights and receiver."""
    need(type(html_bytes) is bytes and 0 < len(html_bytes) <= CAPS[0] and (expected_article_doi == DOI) and callable(guard))
    guard()
    doc = Paper(guard)
    doc.feed(html_bytes.decode('utf-8', 'strict'))
    doc.finish()
    sha = H(html_bytes)
    result = {role: base_result(role, sha) for role in ROLES}
    if not valid_article(doc):
        return result
    for out in result.values():
        out.update(articleDOI=DOI, articleIdentityVerified=True)
    ids = {r: [] for r in ROLES}
    for p in doc.all:
        # Multiple or contradictory id/name attributes are not proof of custody.
        rr = {eqrole(p.attrs[x]) for x in ('id', 'name') if x in p.attrs}
        rr.discard(None)
        if len(rr) > 1:
            for role in rr:
                ids[role].append((p, None))
        elif rr:
            role = next(iter(rr))
            wrap = p if group(p) else next((q for q in p.lineage() if group(q)), None)
            ids[role].append((p, wrap))
    for role, out in result.items():
        guard()
        anchors = ids[role]
        if not anchors:
            out['disposition'] = 'held-no-target-anchor'
            continue
        if len(anchors) != 1:
            out['disposition'] = 'held-duplicate-target-anchor'
            continue
        p, wrap = anchors[0]
        if wrap is None or p.bad or wrap.bad or (not wrap.closed) or p.hidden() or (not any((q.tag == 'body' for q in p.lineage()))) or any((q.tag == 'head' for q in p.lineage())):
            out['disposition'] = 'held-unsupported-anchor-context'
            continue
        if physical_mark(p) - {DOI + '.' + role, DOI.split('journal.')[1] + '.' + role}:
            out['disposition'] = 'held-conflicting-target-identifiers'
            continue
        if p is not wrap and (not (p.tag == 'a' and p.parent is wrap and (not words(textof(p))) and (not p.attrs.get('href')))):
            out['disposition'] = 'held-indirect-target-anchor'
            continue
        if any((q is not p and physical_mark(q) for q in wrap.walk())):
            out['disposition'] = 'held-multiple-physical-targets'
            continue
        if any((physical_mark(q) for q in list(wrap.lineage())[1:])):
            out['disposition'] = 'held-overlapping-physical-targets'
            continue
        out['anchorLineColumn'] = p.where
        for ch in wrap.walk():
            if ch.tag in ('a', 'img') and ('href' in ch.attrs or 'src' in ch.attrs):
                x = artifact(ch, role)
                if x and len(out['publisherRepresentations']) < CAPS[3]:
                    out['publisherRepresentations'].append(x)
                else:
                    out['otherLinksHeld'] += 1
        tabs = [q for q in wrap.walk() if q.tag == 'table']
        if not tabs:
            out['disposition'] = 'held-representation-only-no-native-table' if out['publisherRepresentations'] else 'held-no-native-table'
            continue
        if len(tabs) != 1:
            out['disposition'] = 'held-multiple-or-nested-table'
            continue
        table = tabs[0]
        if table is not wrap:
            chain = []
            cur = table.parent
            while cur is not wrap and cur is not None:
                chain.append(cur)
                cur = cur.parent
            if cur is None or any((q.tag != 'div' or not set((q.attrs.get('class') or '').split()) & {'table-content', 'table-scroll', 'table-wrapper'} for q in chain)):
                out['disposition'] = 'held-table-outside-direct-container'
                continue
        if table.hidden() or table.bad or (not table.closed):
            out['disposition'] = 'held-hidden-or-malformed-table'
            continue
        # If the table has its own identity, an outer publisher figure can still
        # carry a scoped restriction or conflict. It never supplies a positive
        # table/subject/column association.
        envelope = next((q for q in list(wrap.lineage())[1:] if group(q)), None) if wrap is table else None
        project(out, envelope or wrap, table, guard)
    guard()
    need(len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()) <= 5 << 20)
    return result
