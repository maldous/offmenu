import hashlib, unittest
from offmenu.refresh.hoteit import _html as m
D = m.DOI
R = 'pone.0312429.'

def html(body, meta=None):
    return ('<!DOCTYPE html><html><head>' + ('<meta name="citation_doi" content="' + D + '"><link rel="canonical" href="https://journals.plos.org/plosone/article?id=' + D + '">' if meta is None else meta) + '</head><body>' + body + '</body></html>').encode()

def tab(role='t001', subjects='Dish', second='Vitamin C (mg/100 g)', val='0.50', extra=''):
    return '<table id="' + R + role + '"><thead><tr><th>' + subjects + '</th><th>' + second + '</th></tr></thead><tbody><tr><td>Invented dish</td><td>' + val + '</td></tr>' + extra + '</tbody></table>'

def run(body, meta=None):
    return m.capture(html(body, meta), D, lambda: None)

def figure(role, body):
    return '<figure id="' + R + role + '">' + body + '</figure>'

def link(role, size='large'):
    return '<a href="/plosone/article/figure/image?size=' + size + '&amp;id=' + D + '.' + role + '">Publisher image</a>'

class Tests(unittest.TestCase):

    def test_realistic_complete_positive_separate_tables(self):
        raw = html(tab() + tab('t002', 'Arabic sweet', 'Dietary fibre (g per 100 g)', '0.00'))
        res = m.capture(raw, D, lambda: None)
        for role, (n, u, num, st) in {'t001': ('vitamin-c', 'mg', '0.50', 'reported-number'), 't002': ('fiber', 'g', '0.00', 'explicit-zero')}.items():
            v = res[role]
            self.assertEqual((v['physicalRows'], v['physicalCells'], v['qualifiedNumericFields']), (2, 4, 1))
            z = v['cells'][-1]['observation']
            self.assertEqual((z['sourceNutrient'], z['numeratorUnit'], z['nativeNumber'], z['sourceState']), (n, u, num, st))
            self.assertEqual((z['subjectCell'], z['headerCell'], z['basis']), ([2, 1], [1, 2], '100-g-as-headed'))
            self.assertEqual(v['htmlSha256'], hashlib.sha256(raw).hexdigest())
            self.assertFalse(v['public'])
            self.assertEqual(v['ingredientLinks'], 0)

    def test_header_subject_measure_scale_limits(self):
        for h, num in [('Vitamin C (mg)', '2'), ('Vitamin C (100 g/mg)', '2'), ('Vitamin C (mg/100 ml)', '2'), ('Vitamin C (mg/serving)', '2'), ('Vitamin C (g/100 g) % DV', '2'), ('Vitamin A (µg/100 g)', '<2'), ('Vitamin A (µg/100 g)', 'trace'), ('Vitamin A (µg/100 g)', ''), ('Vitamin A (IU/100 g)', '10'), ('Vitamin C (mg/100 g)', '1-4')]:
            with self.subTest(h=h, num=num):
                self.assertEqual(run(tab(second=h, val=num))['t001']['qualifiedNumericFields'], 0)
        for sub in ['Mean', 'N/A', 'total', '—', 'Unknown', 'Not applicable', 'Not analysed', 'Not analyzed', 'No data', 'Not specified', 'unspecified', 'not determined']:
            self.assertEqual(run(tab().replace('Invented dish', sub))['t001']['qualifiedNumericFields'], 0)
        self.assertEqual(run(tab().replace('Invented dish', 'No Data Kitchen Stew'))['t001']['qualifiedNumericFields'], 1)
        for bad in ['Place', 'Ingredient', 'Population', 'Name', 'Amount']:
            self.assertEqual(run(tab(subjects=bad))['t001']['qualifiedNumericFields'], 0)

    def test_physical_spans_not_expanded_wrappers_malformed_and_header_changes(self):
        for table in [tab().replace('<td>0.50', '<td colspan="2">0.50'), tab().replace('<th>Dish', '<th rowspan="2">Dish'), tab().replace('<td>Invented dish</td>', '<div><td>Invented dish</td></div>'), tab().replace('<td>0.50</td>', '<td>0.50'), tab().replace('<tr><td>', '<tr hidden><td>')]:
            v = run(table)['t001']
            self.assertEqual(v['qualifiedNumericFields'], 0)
            self.assertEqual((v['physicalRows'], v['physicalCells']), (2, 4))
        changed = tab(extra='<tr><th>Zone</th><th>Count</th></tr><tr><td>Wrong thing</td><td>99</td></tr>')
        v = run(changed)['t001']
        self.assertEqual(v['qualifiedNumericFields'], 1)
        self.assertNotIn('observation', v['cells'][-1])

    def test_document_identity_and_anchor_context(self):
        for meta in ['', '<meta name="citation_doi" content="10.1371/journal.pone.0000000">', '<meta name="citation_doi" content="' + D + '"><link rel="canonical" href="https://example.org">', '<meta name="citation_doi" content="' + D + '"><base href="https://elsewhere.invalid/">']:
            self.assertEqual(run(tab(), meta)['t001']['disposition'], 'held-article-identity')
        for bad in [tab() + tab(), '<p>' + R + 't001</p>' + tab().replace(' id="' + R + 't001"', ''), figure('t001', '<figcaption>' + tab().replace(' id="' + R + 't001"', '') + '</figcaption>'), figure('t001', tab('t002')), figure('t001', tab('t003'))]:
            self.assertEqual(run(bad)['t001']['qualifiedNumericFields'], 0)
        self.assertEqual(run('<table><tr><td>' + R + 't001</td></tr></table>')['t001']['disposition'], 'held-no-target-anchor')

    def test_links_are_classifications_not_document_content(self):
        good = '/plosone/article/figure/image?id=' + D + '.t001&amp;size=medium'
        note = '<img src="' + good + '"><a href="https://journals.plos.org/plosone/article/figure?id=' + D + '.t001">Open figure</a>'
        bad = ''.join(('<a href="' + x + '">no</a>' for x in ['https://unknown.invalid' + good, good.replace('t001', 't002'), good + '&amp;id=' + D + '.t001', '//journals.plos.org' + good, '/plosone/article/file?id=' + D + '.s002', 'https://journals.plos.org@unknown.invalid' + good, good + '&amp;broken=1', good.replace('medium', 'unreviewed')]))
        v = run(figure('t001', note + bad))['t001']
        self.assertEqual(v['disposition'], 'held-representation-only-no-native-table')
        self.assertEqual((v['physicalRows'], v['qualifiedNumericFields']), (0, 0))
        self.assertEqual(v['otherLinksHeld'], 8)
        self.assertEqual({q['kind'] for q in v['publisherRepresentations']}, {'publisher-figure-image', 'publisher-figure-page'})
        self.assertTrue(all((not x['retrieved'] for x in v['publisherRepresentations'])))
        unknown = run(figure('t002', '<img src="https://untrusted.invalid/no">'))['t002']
        self.assertFalse(unknown['publisherRepresentations'])

    def test_restricted_note_or_unknown_cell_markup_is_not_evidence(self):
        raw = tab().replace(' id="' + R + 't001"', '')
        for caption in ['Used with permission', '<i>Used with </i><b>permission</b>', '<img alt="Copyright another maker" src="z">']:
            v = run(figure('t001', '<figcaption>' + caption + '</figcaption>' + raw))['t001']
            self.assertEqual(v['disposition'], 'held-source-notice')
            self.assertEqual(v['cells'], [])
        for x in ['<span aria-hidden="true">0.50</span>', '0.50<sup>*</sup>', '<a href="other">0.50</a>']:
            v = run(tab(val=x))['t001']
            self.assertEqual(v['qualifiedNumericFields'], 0)
            self.assertIsNone(v['cells'][-1].get('nativeText'))

    def test_controls_and_proper_sibling_scope(self):
        raw = tab().replace(' id="' + R + 't001"', '')
        self.assertEqual(run(figure('t001', '<div class="table-content">' + raw + '</div>'))['t001']['qualifiedNumericFields'], 1)
        self.assertEqual(run(figure('t001', '<section class="related">' + raw + '</section>'))['t001']['qualifiedNumericFields'], 0)
        self.assertEqual(run('<figure><a id="' + R + 't001"></a>' + raw + '</figure>')['t001']['qualifiedNumericFields'], 1)
        self.assertEqual(run('<figure><p><a id="' + R + 't001">other</a></p>' + raw + '</figure>')['t001']['qualifiedNumericFields'], 0)

    def test_article_caption_cannot_become_an_unrelated_positive_or_hide_a_conflict(self):
        for c in ['All figures per serving.', 'Percent daily value only.', 'All data per 100 mL.']:
            v = run('<figure><figcaption>' + c + '</figcaption>' + tab() + '</figure>')['t001']
            self.assertEqual(v['physicalCells'], 4)
            self.assertEqual(v['qualifiedNumericFields'], 0)
        v = run('<figure><figcaption>Used with permission</figcaption>' + tab() + '</figure>')['t001']
        self.assertEqual(v['disposition'], 'held-source-notice')
        self.assertFalse(v['cells'])
        v = run(tab(second='Dietary fibre (g/100 g)', val='125'))['t001']
        self.assertEqual(v['qualifiedNumericFields'], 0)
        self.assertEqual(v['cells'][-1]['state'], 'held-impossible-mass-against-declared-food-basis')
        b = run(tab(), meta='')['t001']
        self.assertIsNone(b['articleDOI'])
        self.assertFalse(b['geometryAssessed'])

    def test_symbol_case_compact_basis_and_conflicting_source_roles(self):
        for bad in ['Vitamin C (Mg/100 g)', 'Vitamin C (MG/100g)', 'Vitamin C (mg/100 G)', 'Vitamin C (g/100 KG)']:
            v = run(tab(second=bad))['t001']
            self.assertEqual(v['qualifiedNumericFields'], 0)
        for header in ['Vitamin C (mg/100g)', 'Vitamin A (μg/100 g)']:
            self.assertEqual(run(tab(second=header))['t001']['qualifiedNumericFields'], 1)
        self.assertEqual(run(tab(subjects='Arabic sweet'))['t001']['qualifiedNumericFields'], 0)
        self.assertEqual(run(tab('t002', 'Traditional dish'))['t002']['qualifiedNumericFields'], 0)
        self.assertEqual(run(tab().replace('Invented dish', '100 g'))['t001']['qualifiedNumericFields'], 0)
        v = run(tab().replace('<table id=', '<table name="pone.0312429.t003" id='))['t001']
        self.assertEqual(v['disposition'], 'held-conflicting-target-identifiers')

    def test_caps_guard_and_encodings(self):
        with self.assertRaises(ValueError):
            m.capture(b'A' * (m.CAPS[0] + 1), D, lambda: None)
        with self.assertRaises(ValueError):
            m.capture(html(tab()), 'other', lambda: None)
        with self.assertRaises(UnicodeError):
            m.capture(b'\xff', D, lambda: None)
        with self.assertRaises(ValueError):
            run('<div>' * 130)
        with self.assertRaises(TimeoutError):
            m.capture(html(tab()), D, lambda: (_ for _ in ()).throw(TimeoutError()))
if __name__ == '__main__':
    unittest.main()
