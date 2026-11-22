"""No I/O. A bounded source-local parser of two separately identified Hoteit tables."""
import hashlib
import json
import re
import unicodedata
from decimal import Decimal
from xml.parsers import expat
import xml.etree.ElementTree as E
DOI = '10.1371/journal.pone.0312429'
ROLES = ('t001', 't002')
CC = 'creativecommons.org/licenses/by/4.0'
XL = '{http://www.w3.org/1999/xlink}href'
H = lambda b: hashlib.sha256(b).hexdigest()
WORDS = lambda s: ' '.join(unicodedata.normalize('NFC', s).split())

def req(b):
    if not b:
        raise ValueError('bounded-jats-input-refused')

def dup(xs):
    return len(xs) != len(set(xs))

def kids(n, t):
    return [x for x in n if x.tag == t]

def lex(n):
    return ''.join(n.itertext())

def child(n, t):
    a = kids(n, t)
    return a[0] if len(a) == 1 else None

def first_packet():
    return {r: {'schema': 'offmenu.hoteit-jats-table/1', 'tableRole': r, 'articleIdentityVerified': False, 'articleLicenceVerified': False, 'physicalRows': 0, 'physicalCells': 0, 'geometryAssessed': False, 'qualifiedNumericFields': 0, 'cells': [], 'disposition': 'held-article-identity-or-licence', 'crossTableLinks': 0, 'ingredientLinks': 0, 'verifiedServings': 0, 'public': False} for r in ROLES}

def parse(b, guard, front_only):
    # Expat's parameter-entity policy is hardened even for the allowed inert DTD
    # declaration. No validation, external subset processing or URI resolution.
    parser = expat.ParserCreate(namespace_separator='}')
    tree = E.TreeBuilder()
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    depth = nodes = 0
    stack = []
    prefixbytes = 0

    def refuse(*a):
        raise ValueError('unapproved-jats-xml-construct')
    parser.ExternalEntityRefHandler = parser.EntityDeclHandler = parser.UnparsedEntityDeclHandler = parser.NotationDeclHandler = refuse

    def dtd(name, sys, public, subset):
        req(not subset and name == 'article' and isinstance(public, str) and isinstance(sys, str) and re.fullmatch('-//(?:NLM|NISO)//DTD (?:JATS \\(Z39\\.96\\) )?Journal (?:Publishing|Archiving and Interchange) DTD[^<>"\\n]{0,180}//EN', public) and (len(sys) <= 256) and re.fullmatch('[A-Za-z0-9_.:/-]+\\.dtd', sys))
    parser.StartDoctypeDeclHandler = dtd

    def tag(s):
        return '{' + s if '}' in s else s

    def collecting():
        return not front_only or len(stack) == 1 or (len(stack) > 1 and stack[1] == 'front')

    def start(name, attrs):
        nonlocal depth, nodes, prefixbytes
        name = tag(name)
        attrs = {tag(k): v for k, v in attrs.items()}
        nodes += 1
        depth += 1
        req(nodes <= 90000 and depth <= 80 and (len(attrs) <= 48) and all((len(s) <= 4096 for s in attrs.values())))
        if nodes % 128 == 0:
            guard()
        stack.append(name)
        if collecting():
            if front_only:
                prefixbytes += sum((len(k) + len(v) for k, v in attrs.items())) + len(name)
                req(prefixbytes <= 512 * 1024)
            tree.start(name, attrs)

    def end(name):
        nonlocal depth
        if collecting():
            tree.end(tag(name))
        stack.pop()
        depth -= 1

    def data(s):
        nonlocal prefixbytes
        if collecting():
            if front_only:
                prefixbytes += len(s)
                req(prefixbytes <= 512 * 1024)
            tree.data(s)
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = data
    for at in range(0, len(b), 16384):
        guard()
        parser.Parse(b[at:at + 16384], False)
    parser.Parse(b'', True)
    guard()
    return tree.close()

def ccurl(s):
    return isinstance(s, str) and s in {p + CC + x for p in ('http://', 'https://') for x in ('', '/')}

def metadata(root):
    if root.tag != 'article':
        return (False, False)
    front = child(root, 'front')
    meta = child(front, 'article-meta') if front is not None else None
    if meta is None:
        return (False, False)
    ds = [n for n in kids(meta, 'article-id') if n.get('pub-id-type') == 'doi']
    ident = len(ds) == 1 and len(ds[0]) == 0 and ((ds[0].text or '').strip() == DOI)
    if not ident:
        return (False, False)
    perm = child(meta, 'permissions')
    lic = child(perm, 'license') if perm is not None else None
    if lic is None:
        return (True, False)
    if lic.get('license-type') not in (None, 'open-access', 'open', 'cc-by') or any((x.tag not in ('license', 'license-p', 'ext-link', 'italic', 'bold', '{http://www.niso.org/schemas/ali/1.0/}license_ref') for x in lic.iter())):
        return (True, False)
    raw = WORDS(lex(lic))
    links = []
    if lic.get(XL):
        links.append(lic.get(XL))
    for x in lic.iter():
        if x is lic:
            continue
        if x.tag in ('ext-link', '{http://www.niso.org/schemas/ali/1.0/}license_ref'):
            h = x.get(XL) or WORDS(lex(x))
            links.append(h)
    # A license identifier and an affirmative grant in the same permissions
    # object are separate requirements; "not licensed under ..." is not a grant.
    aff = bool(re.search('\\b(?:this (?:is an? (?:open[ -]access )?)?article(?: is)?|this work is|the article is)\\s*,?\\s*(?:distributed|licensed|made available|published) under (?:the terms of )?(?:the |a )?Creative Commons Attribution(?: 4[.]0(?: International)?)? Licen[cs]e\\b', raw, re.I))
    negative = re.search('\\b(?:not|except|excluding|prohibit(?:s|ed)?|permission required|all rights reserved|noncommercial|no derivatives|sharealike)\\b', WORDS(lex(perm)), re.I)
    return (True, bool(aff and links and all((ccurl(h) for h in links)) and (not negative)))

def target(v):
    for i, r in enumerate(ROLES, 1):
        if v in (DOI + '.' + r, 'pone.0312429.' + r, 'T' + str(i)):
            return r
    return None

def wrap_evidence(w):
    ids = [w.get('id')] if w.get('id') else []
    obj = [x for x in kids(w, 'object-id') if x.get('pub-id-type') == 'doi']
    seen = {target(s) for s in ids} | {target(WORDS(lex(x))) if not len(x) else None for x in obj}
    # Only a full native DOI string is accepted as an object-id of type doi.
    bad = bool(len(obj) > 1 or any((WORDS(lex(x)) not in [DOI + '.' + r for r in ROLES] or len(x) for x in obj)))
    if ids and (not target(ids[0])):
        bad = True
    roles = seen - {None}
    for label in kids(w, 'label') + kids(w, 'caption'):
        number = re.match('^Table\\s+(\\d+)\\b', WORDS(lex(label)), re.I)
        if number and roles != {f't{int(number[1]):03d}'}:
            bad = True
    return (roles, bad)

def plain(c):
    inline = {'bold', 'italic', 'underline', 'roman', 'monospace', 'sc', 'sans-serif'}
    return all((n.tag in inline and (not n.attrib) for n in c.iter() if n is not c))

def hidden(n):
    return any((k in n.attrib for k in ('style', 'hidden', 'content-type', 'specific-use', 'aria-hidden'))) or n.get('class', '') not in ('', 'nowrap')

def itemspan(c, a):
    v = c.get(a, '1')
    if not re.fullmatch('[1-9][0-9]?', v):
        return 0
    return int(v)
SUB = {'dish', 'dishes', 'dish name', 'name of dish', 'traditional dish', 'traditional dishes', 'lebanese traditional dishes', 'composite dish', 'composite dishes', 'food', 'food name', 'food item', 'name of arabic sweet', 'arabic sweet', 'arabic sweets', 'traditional sweets', 'sweets', 'sweet', 'name of sweet', 'sweet name'}
MISSING = {'na', 'n/a', 'nd', 'nr', 'none', 'unknown', 'not applicable', 'not available', 'not reported', 'not analyzed', 'not analysed', 'not detected', 'not determined', 'not measured', 'not specified', 'unspecified', 'unavailable', 'no data', 'no value', 'data not available', 'missing'}

# A numeric label composed solely of measurement tokens cannot identify a food.
QUANTITY_WORDS = frozenset("""
    g gr gm gms gram grams gramme grammes kg kilogram kilograms mg milligram
    milligrams μg mcg microgram micrograms ml milliliter milliliters millilitre
    millilitres l liter liters litre litres oz ounce ounces lb lbs pound pounds
    kcal kj iu cup cups tsp tsps teaspoon teaspoons tbsp tbsps tablespoon
    tablespoons fl fluid serving servings portion portions percent dv
    per to x
""".split())

def subject(s):
    n = WORDS(s).casefold()
    measured = unicodedata.normalize('NFKC', n)
    if any(ch.isnumeric() for ch in measured):
        words = re.findall(r'[^\W\d_]+', measured)
        if all(word in QUANTITY_WORDS for word in words):
            return False
    return n not in MISSING | SUB and any((x.isalpha() for x in n)) and (not re.match('^(?:mean|median|average|summary|range|total|sd|standard deviation)\\b', n))
NUT = '(?i:(?:(?:total|dietary|total dietary) )?fib(?:er|re)|vitamin [ACE])'
MAS = '(g|mg|µg|μg)'
BAS = '100\\s*g(?:\\s+(?:of\\s+)?(?i:food|dish|edible portion|sample|product|sweets?))?'
NAMES = {'fiber': 'fiber', 'vitamin a': 'vitamin-A', 'vitamin c': 'vitamin-C', 'vitamin e': 'vitamin-E'}
UNITS = {'fiber': 'g', 'vitamin-A': 'µg', 'vitamin-C': 'mg', 'vitamin-E': 'mg'}

def nameunit(n, u):
    n = n.casefold()
    n = 'fiber' if 'fib' in n else NAMES.get(n)
    u = u.replace('μ', 'µ')
    return (n, u) if n and UNITS[n] == u else None

def declared(headers):
    # Accept a closed measurement grammar over an entire native header chain.
    # Additional parents cannot be discarded just because one leaf looks useful.
    hs = [WORDS(s).replace('⁄', '/') for s in headers]
    if not hs:
        return None
    if any((re.search('(?i)(?:%|daily|contribution|serving|portion size|quartile|confidence|range|deviation|average requirement)', s) for s in hs)):
        return None
    numerator = unit = None
    basis = False

    def setnu(n, u):
        nonlocal numerator, unit
        if numerator is not None and numerator.casefold() != n.casefold():
            return False
        if u and unit is not None and (unit != u):
            return False
        numerator = n
        if u:
            unit = u
        return True
    for s in hs:
        m = re.fullmatch('(' + NUT + ')\\s*\\(\\s*' + MAS + '\\s*(?:/| per )\\s*' + BAS + '\\s*\\)', s)
        if m:
            if basis or not setnu(*m.groups()):
                return None
            basis = True
            continue
        m = re.fullmatch('(' + NUT + ')\\s*\\(\\s*' + MAS + '\\s*\\)', s)
        if m:
            if not setnu(*m.groups()):
                return None
            continue
        if re.fullmatch(NUT, s):
            if not setnu(s, None):
                return None
            continue
        m = re.fullmatch('\\(?\\s*' + MAS + '\\s*(?:/| per )\\s*' + BAS + '\\s*\\)?', s)
        if m:
            if basis or unit is not None:
                return None
            unit = m.group(1)
            basis = True
            continue
        if re.fullmatch('(?:(?i:nutrient(?:s| content| composition)?|nutritional composition|amount|content|composition)\\s*[:(]?\\s*)?(?i:per)\\s*' + BAS + '\\s*\\)?', s):
            if basis:
                return None
            basis = True
            continue
        return None
    return nameunit(numerator, unit) if numerator and unit and basis else None

def lexstate(s):
    x = s.strip()
    if not x:
        return 'empty-not-zero'
    if re.fullmatch('[0-9]{1,8}(?:\\.[0-9]{1,8})?', x):
        return 'reported-number' if Decimal(x) else 'explicit-zero'
    if x.casefold() in ('tr', 'tr.', 'trace'):
        return 'trace-not-zero'
    if re.match('^(?:[<>≤≥]|&lt;|&gt;)', x):
        return 'bound-not-point'
    if re.search('(?:±|\\+/-|[–—]|\\s-\\s)', x):
        return 'spread-not-point'
    return 'other-documentary'

def mark(o, state):
    o['disposition'] = state

# Only a declaration governing the values as a whole can override a native
# amount header. A caption describing several column groups supplies no basis.
CAPTION_MASS_UNIT = r"(?:[µμmkn]?g|mcg|(?:micro|milli|kilo|nano)?gram(?:me)?s?)"
PER_SERVING = (
    rf"(?:{CAPTION_MASS_UNIT}\s+)?per[ -]+(?:a\s+)?"
    rf"(?:\d+(?:\.\d+)?[ -]*{CAPTION_MASS_UNIT}[ -]+)?(?:serving|portion)"
)
TABLE_BASIS_DECLARATION = re.compile(
    r"\b(?:all\s+(?:values|measurements|results|amounts|data)\b|"
    r"(?:values|measurements|results|amounts|data)(?=\s+(?:are|were|reported|expressed)\b))\s*"
    r"(?:(?:in (?:this|the) table)\s+)?(?:(?:are|were)\s+|[:=]\s*|\s+)"
    r"(?:(?:reported|expressed|given|shown|presented|calculated)\s+)?"
    r"(?:(?:as|in|on|for)\s+)?(?:a\s+)?"
    rf"(?:{PER_SERVING}|(?:percent(?:ages?)?|%)\s*(?:of\s+)?"
    r"(?:(?:the|recommended)\s+)*daily\s+values?|%\s*DV)\b",
    re.I,
)

def conflicting_caption(w, table):
    for caption in kids(w, 'caption') + kids(table, 'caption'):
        blocks = kids(caption, 'title') + kids(caption, 'p') or [caption]
        if any(TABLE_BASIS_DECLARATION.search(WORDS(lex(block))) for block in blocks):
            return True
    return False

def table_capture(w, o, guard):
    tabs = list(w.iter('table'))
    if len(tabs) != 1:
        mark(o, 'held-image-or-locator-only' if not tabs and any((n.tag in ('graphic', 'media', 'inline-graphic') for n in w.iter())) else 'held-no-single-native-table')
        return
    t = tabs[0]
    alts = child(w, 'alternatives')
    if t not in w and (not (alts is not None and t in alts)):
        mark(o, 'held-indirect-table')
        return
    rows = list(t.iter('tr'))
    allcells = [c for c in t.iter() if c.tag in ('th', 'td')]
    req(len(rows) <= 800 and len(allcells) <= 12000)
    o.update(physicalRows=len(rows), physicalCells=len(allcells), geometryAssessed=True)
    parent = {c: p for p in t.iter() for c in p}
    owned = {r: [] for r in rows}
    for c in allcells:
        p = parent.get(c)
        while p is not None and p not in owned:
            p = parent.get(p)
        if p is not None:
            owned[p].append(c)
    cells = {}
    raw = {}
    geometry = bool(rows) and (not any((hidden(x) for x in (w, t))))
    idx = {r: i + 1 for i, r in enumerate(rows)}
    for r in rows:
        ri = idx[r]
        guard()
        pr = parent[r]
        geometry &= pr is t or (pr.tag in ('thead', 'tbody', 'tfoot') and parent[pr] is t and (not hidden(pr)))
        geometry &= all((c.tag in ('td', 'th') for c in r)) and (not hidden(r))
        for ci, c in enumerate(owned[r], 1):
            ss = lex(c)
            req(len(ss.encode()) <= 8192)
            tx = ss if plain(c) and (not any((hidden(node) for node in (w, t, pr, r, c)))) else None
            row = {'r': ri, 'c': ci, 'tag': c.tag, 'rowspan': c.get('rowspan', '1'), 'colspan': c.get('colspan', '1'), 'sourceLexemeSha256': H(ss.encode()), 'state': 'source-native-text' if tx is not None else 'held-non-simple-markup'}
            if tx is not None:
                row['nativeText'] = tx
            o['cells'].append(row)
            cells[c] = row
            raw[c] = tx
            geometry &= parent[c] is r and (not hidden(c)) and (not c.get('headers')) and (c.get('scope') in (None, 'row', 'col', 'colgroup')) and (itemspan(c, 'colspan') > 0) and (itemspan(c, 'rowspan') > 0)
    if sum(map(len, owned.values())) != len(allcells):
        mark(o, 'held-unassigned-physical-cell')
        return
    sec = [c.tag for c in t if c.tag not in ('colgroup', 'col', 'caption')]
    if not (sec in (['thead', 'tbody'], ['thead', 'tbody', 'tfoot']) or all((x == 'tr' for x in sec))):
        geometry = False
    if alts is not None and t in alts and hidden(alts):
        geometry = False
    if not geometry:
        mark(o, 'held-complex-physical-geometry')
        return
    header = []
    body = []
    foot = []
    if 'thead' in sec:
        header = [r for r in rows if parent[r].tag == 'thead']
        body = [r for r in rows if parent[r].tag == 'tbody']
        foot = [r for r in rows if parent[r].tag == 'tfoot']
    else:
        for r in rows:
            if not body and owned[r] and all((c.tag == 'th' for c in owned[r])):
                header.append(r)
            else:
                body.append(r)
    if not 1 <= len(header) <= 5 or not body:
        mark(o, 'held-no-native-header-grid')
        return
    grid = {}
    W = 0
    for ri, r in enumerate(header):
        col = 0
        for c in owned[r]:
            while (ri, col) in grid:
                col += 1
            nr, nc = (itemspan(c, 'rowspan'), itemspan(c, 'colspan'))
            if c.tag not in ('th', 'td') or raw[c] is None or c.get('scope') == 'row' or (col + nc > 64) or (ri + nr > len(header)):
                mark(o, 'held-ambiguous-header-grid')
                return
            for y in range(ri, ri + nr):
                for x in range(col, col + nc):
                    if (y, x) in grid:
                        mark(o, 'held-overlapping-header-grid')
                        return
                    grid[y, x] = c
            col += nc
            W = max(W, col)
    if not W or len(grid) != len(header) * W:
        mark(o, 'held-incomplete-header-grid')
        return
    chains = [list(dict.fromkeys((grid[y, x] for y in range(len(header))))) for x in range(W)]
    labels = [[raw[c] for c in chain] for chain in chains]
    sub = [i for i, hs in enumerate(labels) if len(hs) == 1 and WORDS(hs[0]).casefold() in SUB]
    semantics = [declared(hs) for hs in labels]
    if len(sub) != 1 or dup([v for v in semantics if v]):
        mark(o, 'held-ambiguous-subject-or-nutrient-axis')
        return
    si = sub[0]
    sl = WORDS(labels[si][0]).casefold()
    if o['tableRole'] == 't001' and 'sweet' in sl or (o['tableRole'] == 't002' and 'dish' in sl):
        mark(o, 'held-subject-role-mismatch')
        return
    # A merged body label may govern several data rows. Do not invent an expansion.
    if any((len(owned[r]) != W or any((itemspan(c, 'rowspan') != 1 or itemspan(c, 'colspan') != 1 or (c.tag == 'th' and (i != si or c.get('scope') != 'row')) or (c.tag == 'td' and c.get('scope') not in (None, 'row')) for i, c in enumerate(owned[r]))) for r in body)):
        mark(o, 'held-ambiguous-body-grid')
        return
    caption_conflict = conflicting_caption(w, t)
    for r in body:
        guard()
        cs = owned[r]
        s = raw[cs[si]]
        for ci, c in enumerate(cs):
            item = cells[c]
            item['nativeHeaderCells'] = [[cells[h]['r'], cells[h]['c']] for h in chains[ci]]
            ls = ' '.join(labels[ci])
            if semantics[ci] and caption_conflict:
                item['axisDisposition'] = 'held-conflicting-table-basis'
            elif ci != si and (not semantics[ci]):
                item['axisDisposition'] = 'held-relative-contribution' if re.search('(?i)(?:%|daily value|daily contribution|contribution to)', ls) else 'held-serving-or-volume-basis' if re.search('(?i)(?:/|per)\\s*(?:100\\s*ml|serving)', ls) else 'held-unresolved-native-axis'
        if caption_conflict or s is None or not subject(s):
            continue
        for ci, sem in enumerate(semantics):
            c = cs[ci]
            tx = raw[c]
            if not sem or tx is None:
                continue
            n, u = sem
            st = lexstate(tx)
            row = cells[c]
            row['state'] = st
            row['headerCells'] = [[cells[h]['r'], cells[h]['c']] for h in chains[ci]]
            row['subjectCell'] = [idx[r], si + 1]
            if st not in ('reported-number', 'explicit-zero'):
                continue
            if Decimal(tx.strip()) > {'g': 100, 'mg': 100000, 'µg': 100000000}[u]:
                row['state'] = 'held-physically-incompatible-mass'
                continue
            row['observation'] = {'nativeNumber': tx.strip(), 'nutrientRole': n, 'numeratorUnit': u, 'basis': '100-g-as-headed', 'sourceState': st}
            o['qualifiedNumericFields'] += 1
    mark(o, 'private-native-table-some-quantities' if o['qualifiedNumericFields'] else 'private-native-table-no-qualified-quantity')

def local_restriction(w):
    # Check only this owner's native notice-bearing children. A group's credit
    # governs descendants, but a sibling table's own notice does not.

    def belongs(n):
        for a in n:
            if a.tag in ('table-wrap', 'table-wrap-group'):
                continue
            yield a
            yield from belongs(a)
    for x in belongs(w):
        if x.tag in ('permissions', 'license', 'attrib', 'copyright-statement'):
            return True
        if x.tag in ('caption', 'table-wrap-foot', 'fn') and re.search('(?i)\\b(?:reproduced|reprinted|adapted|copyright|permission|courtesy)\\b|©', lex(x)):
            return True
    return False

def capture(xml_bytes, expected_article_doi, guard):
    req(type(xml_bytes) is bytes and 0 < len(xml_bytes) <= 2 * 1024 * 1024 and (expected_article_doi == DOI) and callable(guard))
    guard()
    out = first_packet()
    ident, lic = metadata(parse(xml_bytes, guard, True))
    for o in out.values():
        o.update(articleIdentityVerified=ident, articleLicenceVerified=lic, xmlSha256=H(xml_bytes))
    if not ident or not lic:
        guard()
        return out
    doc = parse(xml_bytes, guard, False)
    body = child(doc, 'body')
    if body is None:
        for o in out.values():
            mark(o, 'held-no-single-article-body')
        guard()
        return out
    ps = {c: p for p in body.iter() for c in p}
    targets = {r: [] for r in ROLES}
    for w in body.iter('table-wrap'):
        roles, bad = wrap_evidence(w)
        bad |= hidden(body) or hidden(doc)
        p = ps.get(w)
        while p is not None and p is not body:
            if p.tag not in ('p', 'sec', 'table-wrap-group') or hidden(p):
                bad = True
            p = ps.get(p)
        for role in roles:
            targets[role].append((w, bad or len(roles) != 1))
    for r, o in out.items():
        guard()
        match = targets[r]
        if len(match) != 1 or match[0][1]:
            mark(o, 'held-ambiguous-target-or-owner' if match else 'held-target-not-present')
            continue
        w = match[0][0]
        # Distinct third-party rights, expressive notes and attribution cannot be
        # licensed by copying the article-wide flag onto those fields.
        owners = [w]
        p = ps.get(w)
        while p is not None and p is not body:
            if p.tag == 'table-wrap-group':
                owners.append(p)
            p = ps.get(p)
        if hidden(w) or any((local_restriction(q) for q in owners)):
            mark(o, 'held-table-specific-rights')
            continue
        table_capture(w, o, guard)
    guard()
    req(len(json.dumps(out, ensure_ascii=False, separators=(',', ':')).encode()) <= 6 * 1024 * 1024)
    return out
