"""Read only attributed table geometries from the fixed scientific publication, never prose data or clinical guidance."""
import hashlib, json, math, re, unicodedata
from ._jats import declared, subject
DOI = '10.1371/journal.pone.0312429'
W = lambda o: json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode() + b'\n'
H = lambda b: hashlib.sha256(b).hexdigest()

def need(v):
    if not v:
        raise ValueError('private-table-condition')

def norm(v):
    return ' '.join(unicodedata.normalize('NFKC', v).replace('μ', 'µ').lower().split())

def aligned(mark, table):
    overlap = min(mark[2], table[2]) - max(mark[0], table[0])
    return overlap >= min(mark[2] - mark[0], table[2] - table[0], 150) * 0.6

def scalar(text):
    n = text.strip()
    if not n:
        return 'empty'
    if re.fullmatch('[0-9]{1,9}(?:\\.[0-9]{1,9})?', n):
        return 'reported-zero' if not any((c in '123456789' for c in n)) else 'reported-number'
    if n.casefold() in ('tr', 'tr.', 'trace', 'traces'):
        return 'source-trace-not-zero'
    if re.fullmatch('(?:<|≤|>|≥)\\s*\\d+(?:\\.\\d+)?', n):
        return 'source-bound-not-point'
    return 'other-documentary'

def data_like(s):
    return scalar(s) in ('reported-number', 'reported-zero', 'source-trace-not-zero', 'source-bound-not-point')

def bbox(b):
    need(len(b) == 4 and all((type(z) in (int, float) and math.isfinite(z) and (abs(z) < 4000) for z in b)) and (b[2] > b[0]) and (b[3] > b[1]))
    return list(b)

def project(role, page, grid, header_id, sh, guard):
    # grid is the real spatial table parser output. Geometry supports parents; textual similarity never creates a row identity.
    rows = grid['rows']
    need(2 <= len(rows) <= 300 and role in ('t001', 't002'))
    cells = []
    hrows = []
    started = False
    observations = 0
    lexical = 0
    disps = {}
    ids = set()
    data_count = 0
    for ri, raw in enumerate(rows, 1):
        guard()
        need(0 < len(raw) <= 48)
        one = []
        for ci, c in enumerate(raw, 1):
            if c is None:
                continue
            xy = bbox(c['box'])
            tx = c['text']
            need(type(tx) is str and len(tx.encode()) <= 6144)
            aid = f"p{page}/g{grid['ordinal']}/r{ri}/c{ci}"
            ev = H(W([sh, role, aid, xy, H(tx.encode())]))
            need(aid not in ids)
            ids.add(aid)
            one.append(dict(ref=aid, text=tx, bbox=xy, witness=ev))
        cells += one
        lexical += len(one)
        looks = len(one) >= 4 and sum((data_like(z['text']) for z in one)) >= 2
        if not started and (not looks):
            if len(hrows) < 8:
                hrows.append(one)
            else:
                hrows = []
                started = True
            continue
        if not started:
            started = True
        # Header or note interrupts verified header inheritance on this page. Preserve physical cells.
        if not looks:
            hrows = []
            continue
        data_count += 1
        # All nutritional claims must attach to one native named subject with an independently textual name header.
        ident = []
        hh = {}
        for z in one:
            x = (z['bbox'][0] + z['bbox'][2]) / 2
            hs = []
            for hr in hrows:
                cover = [q for q in hr if q['bbox'][0] + 0.01 < x < q['bbox'][2] - 0.01]
                if len(cover) > 1:
                    hs = []
                    break
                if cover and cover[0]['text'].strip():
                    hs.extend(cover)
            header = ' '.join((u['text'] for u in hs))
            hh[z['ref']] = (hs, header)
            if norm(header).rstrip(':') in ('name of dish', 'name of traditional dish', 'traditional dish', 'traditional dishes', 'composite dish', 'composite dishes', 'dish', 'dishes', 'dish name', 'arabic sweets', 'arabic sweet', 'sweet name', 'name of sweet', 'name of arabic sweet', 'arabic sweet name', 'food name', 'food item', 'food') and subject(z['text']) and (not data_like(z['text'])) and (not (role == 't001' and 'sweet' in norm(header) or (role == 't002' and 'dish' in norm(header)))):
                ident.append(z)
        for z in one:
            st = scalar(z['text'])
            hs, header = hh[z['ref']]
            measurement = declared([h['text'] for h in hs])
            reason = 'unqualified-source-cell'
            if re.search('%|daily value|daily contribution|\\bDV\\b', header, re.I):
                reason = 'source-daily-value-or-percentage-not-amount'
            elif st in ('source-bound-not-point', 'source-trace-not-zero', 'empty'):
                reason = st
            elif len(ident) == 1 and measurement and (st in ('reported-zero', 'reported-number')):
                nutrient, unit = measurement
                reason = 'source-reported-per-100g'
                z['observation'] = {'subjectCell': ident[0]['ref'], 'headerCells': [h['ref'] for h in hs], 'nutrient': nutrient.lower(), 'numeratorUnit': unit, 'sourceBasis': '100g-food', 'nativeNumber': z['text'].strip(), 'state': st, 'edition': DOI, 'sourceTable': role, 'sourceSha256': sh}
                observations += 1
            z['disposition'] = reason
            disps[reason] = disps.get(reason, 0) + 1
    return dict(sourceTable=role, page=page, ordinal=grid['ordinal'], pageAnchor=header_id, physicalGridRows=len(rows), structuralDataRows=data_count, physicalCellCount=lexical, qualifiedNumericFields=observations, dispositions=disps, cells=cells)

def capture(pdf, asset, guard):
    results = []
    stats = []
    pages = len(pdf.pages)
    need(1 <= pages <= 64)
    for pagei, p in enumerate(pdf.pages, 1):
        guard()
        try:
            # Affirmative local caption/DOI. Refuse adjacent table ambiguity; no global adjacency or heading by table order.
            candidates = {}
            for n, suff in [(1, 't001'), (2, 't002')]:
                patterns = ['(?im)^\\s*Table\\s+' + str(n) + '\\.\\s+(?:total\\s+fib(?:er|re)s?|[\\[(]continued[\\])])', '(?i)(?:https?://doi\\.org/)?10\\.1371/journal\\.pone\\.0312429\\.' + suff + '(?![a-z\\d])']
                for i, pat in enumerate(patterns):
                    for hit in p.search(pat, return_chars=False):
                        candidates.setdefault(suff, []).append((i, bbox((hit['x0'], hit['top'], hit['x1'], hit['bottom']))))
            if not candidates:
                continue
            guard()
            tt = p.find_tables()
            guard()
            pageStats = dict(page=pagei, namedTables=list(candidates), ruledGrids=len(tt), heldIndeterminate=0)
            stats.append(pageStats)
            for ti, t in enumerate(tt, 1):
                xy = bbox(t.bbox)
                refs = []
                rows = t.rows
                if len(rows) < 2 or not 4 <= len(rows[0].cells) <= 48:
                    pageStats['heldIndeterminate'] += 1
                    continue
                for k, marks in candidates.items():
                    # One matching caption directly above or exact table DOI directly below; intervening other grid/anchor disallows.
                    near = [(kind, y) for kind, y in marks if aligned(y, xy) and (kind == 0 and 0 <= xy[1] - y[3] <= 60 or (kind == 1 and 0 <= y[1] - xy[3] <= 85))]
                    if len(near) != len(marks) or len({kind for kind, _ in near}) != len(near):
                        continue
                    # no two-role projection on an ambiguous page
                    if len(candidates) > 1:
                        continue
                    # do not assign a caption/DOI on a more complex physical page
                    if len(tt) > 1:
                        continue
                    refs.append((k, near))
                if len(refs) != 1:
                    pageStats['heldIndeterminate'] += 1
                    continue
                k, mk = refs[0]
                xx = t.extract()
                need(len(xx) == len(rows))
                grid = []
                # Check adjacent table metadata too, without copying these surrounding lines.
                band = (max(0, xy[0] - 10), max(0, xy[1] - 85), min(p.width, xy[2] + 10), min(p.height, xy[3] + 75))
                notice = p.crop(band).extract_text() or ''
                if re.search('©|copyright|courtesy of|reproduced (?:from|with)|used with permission|adapted from|source\\s*:', notice, re.I):
                    pageStats['heldIndeterminate'] += 1
                    continue
                for rr, lex in zip(rows, xx, strict=True):
                    need(len(rr.cells) == len(lex))
                    grid.append([dict(box=bb, text=x or '') if bb is not None else None for bb, x in zip(rr.cells, lex, strict=True)])
                results.append(project(k, pagei, {'ordinal': ti, 'rows': grid}, mk, asset, guard))
                guard()
        finally:
            p.close()
    return (results, stats)
