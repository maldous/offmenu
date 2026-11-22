import json, unittest
from offmenu.refresh.hoteit import _jats as m
d = m.DOI
pr = '<permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"><license-p>This article is distributed under the terms of the Creative Commons Attribution License; credit the author.</license-p></license></permissions>'

def xml(w, auth=pr, doi=d, pre='', head=''):
    return (pre + '<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta><article-id pub-id-type="doi">' + doi + '</article-id>' + auth + head + '</article-meta></front><body><sec>' + w + '</sec></body></article>').encode()

def wrap(t='', i=1, meta='', aid=None, start=''):
    return '<table-wrap id="' + ('pone.0312429.t00' + str(i) if aid is None else aid) + '">' + meta + start + t + '</table-wrap>'

def one(b, r='t001'):
    return m.capture(b, d, lambda: None)[r]

def simple(h='Vitamin C (mg/100g)', v='10', s='Invented dish', hh='Dish'):
    return '<table><thead><tr><th>' + hh + '</th><th>' + h + '</th></tr></thead><tbody><tr><td>' + s + '</td><td>' + v + '</td></tr></tbody></table>'

def grouped():
    return '<table><thead><tr><th rowspan="2">Food name</th><th colspan="2">Nutrient content per 100 g of food</th><th colspan="2">% daily contribution per serving</th></tr><tr><th>Fiber (g)</th><th>Vitamin A (µg)</th><th>Fiber (g)</th><th>Vitamin A (µg)</th></tr></thead><tbody><tr><td>Invented dish</td><td>0.00</td><td>30</td><td>150</td><td>3</td></tr><tr><td>Another invented dish</td><td>tr.</td><td>1 ± 0.4</td><td>3</td><td>4</td></tr></tbody></table>'

class J(unittest.TestCase):

    def test_two_real_paths_on_invented(self):
        b = xml(wrap(grouped(), meta='<object-id pub-id-type="doi">' + d + '.t001</object-id><caption><p>Amounts per serving and daily contributions</p></caption>') + wrap(simple(v='0', hh='Sweet'), 2))
        a = m.capture(b, d, lambda: None)
        self.assertEqual([a[k]['qualifiedNumericFields'] for k in m.ROLES], [2, 1])
        o = a['t001']
        self.assertTrue(o['articleIdentityVerified'] and o['articleLicenceVerified'])
        self.assertEqual((o['physicalRows'], o['physicalCells']), (4, 17))
        c = {(c['r'], c['c']): c for c in o['cells']}
        self.assertEqual(c[3, 2]['observation']['sourceState'], 'explicit-zero')
        self.assertEqual(c[3, 2]['observation']['nativeNumber'], '0.00')
        self.assertEqual(c[3, 3]['nativeHeaderCells'], [[1, 2], [2, 2]])
        self.assertEqual(c[3, 4]['axisDisposition'], 'held-relative-contribution')
        self.assertEqual(c[4, 2]['state'], 'trace-not-zero')
        self.assertEqual(c[4, 3]['state'], 'spread-not-point')
        self.assertEqual(c[3, 3]['subjectCell'], [3, 1])

    def test_licence_article_source_only(self):
        for l in ('', pr.replace('/by/4.0/', '/by-sa/4.0/'), pr.replace('/by/4.0/', '/by/3.0/'), pr.replace('is distributed', 'is not distributed'), pr + pr, pr.replace('This article is distributed under the terms of the Creative Commons Attribution License', 'Open access'), pr.replace('This article', 'That figure'), pr.replace('<license xlink:', '<license license-type="closed-access" xlink:'), pr.replace('</permissions>', '<copyright-statement>All rights reserved</copyright-statement></permissions>')):
            if l == pr:
                continue
            a = one(xml(wrap(simple(), meta=pr), l))
            self.assertTrue(a['articleIdentityVerified'])
            self.assertFalse(a['articleLicenceVerified'])
            self.assertFalse(a['cells'])
        for args in ({'doi': d + 'x'}, {'head': '<article-id pub-id-type="doi">' + d + '</article-id>'}):
            a = one(xml(wrap(simple()), **args))
            self.assertFalse(a['articleIdentityVerified'] or a['cells'])
        self.assertTrue(one(xml(wrap(simple()), pr.replace('https://', 'http://')))['articleLicenceVerified'])
        self.assertTrue(one(xml(wrap(simple()), pr.replace('This article is distributed', 'This is an open access article distributed')))['articleLicenceVerified'])

    def test_no_dtd_reads_or_entities(self):
        good = '<!DOCTYPE article PUBLIC "-//NLM//DTD JATS (Z39.96) Journal Publishing DTD v1.2//EN" "https://uncontacted.invalid/jats.dtd">'
        self.assertEqual(one(xml(wrap(simple()), pre=good))['qualifiedNumericFields'], 1)
        for pre in ('<!DOCTYPE article [<!ENTITY specimen "invented">]>', '<!DOCTYPE article [ ]>', '<!DOCTYPE article SYSTEM "invented.dtd">', good.replace('NLM', 'UNRECOGNIZED')):
            with self.assertRaises(ValueError):
                one(xml(wrap(simple()), pre=pre))

    def test_same_article_attributable_role(self):
        for w in (wrap(simple()) + wrap(simple()), wrap(simple(), meta='<object-id pub-id-type="doi">' + d + '.t002</object-id>'), '<sub-article>' + wrap(simple()) + '</sub-article>', wrap(simple(), meta='<attrib>Other publisher</attrib>'), wrap(simple(), meta='<caption><p>Reproduced by permission</p></caption>')):
            o = one(xml(w))
            self.assertEqual(o['qualifiedNumericFields'], 0)
            self.assertFalse(o['cells'])
        o = one(xml(wrap('<graphic xlink:href="image-publisher.png"/>', aid='T1')))
        self.assertEqual(o['disposition'], 'held-image-or-locator-only')
        self.assertFalse(o['geometryAssessed'])
        self.assertTrue(one(xml(wrap(simple()) + wrap(simple(hh='Sweet'), 2)))['qualifiedNumericFields'])

    def test_group_rights_governs_only_owned_tables(self):
        t1 = wrap(simple())
        t2 = wrap(simple(hh='Sweet'), 2)
        for credit in ('<attrib>Licensed for this use</attrib>', '<permissions><license/></permissions>', '<caption><p>Used by permission.</p></caption>', '<table-wrap-foot><fn>Adapted by permission</fn></table-wrap-foot>'):
            a = m.capture(xml('<table-wrap-group>' + credit + '<table-wrap-group>' + t1 + '</table-wrap-group></table-wrap-group>' + t2), d, lambda: None)
            self.assertEqual((a['t001']['disposition'], a['t001']['cells'], a['t002']['qualifiedNumericFields']), ('held-table-specific-rights', [], 1))
        # The first table's restriction does not govern the group's second table.
        a = m.capture(xml('<table-wrap-group>' + wrap(simple(), meta='<attrib>By permission</attrib>') + t2 + '</table-wrap-group>'), d, lambda: None)
        self.assertEqual((a['t001']['qualifiedNumericFields'], a['t002']['qualifiedNumericFields']), (0, 1))

    def test_basis_unit_missing_and_native_cells(self):
        for h in ('Vitamin C (mg)', 'Vitamin C (mg/serving)', 'Vitamin C (Mg/100g)', 'Vitamin C (mg/100mL)', 'Vitamin D (mg/100g)', 'Vitamin C daily value (mg/100g)'):
            o = one(xml(wrap(simple(h))))
            self.assertEqual(o['qualifiedNumericFields'], 0)
            self.assertEqual(len(o['cells']), 4)
        for x in ('Not applicable', 'Not analysed', 'No data', 'mean', '—', '127', 'unknown'):
            self.assertFalse(one(xml(wrap(simple(s=x))))['qualifiedNumericFields'])
        self.assertEqual(one(xml(wrap(simple(s='No Data Kitchen Stew'))))['qualifiedNumericFields'], 1)
        for s, st in (('trace', 'trace-not-zero'), ('&lt;2', 'bound-not-point'), ('', 'empty-not-zero'), ('3 ± 2', 'spread-not-point'), ('100001', 'held-physically-incompatible-mass')):
            o = one(xml(wrap(simple(v=s))))
            self.assertEqual(o['qualifiedNumericFields'], 0)
            self.assertEqual(o['cells'][-1]['state'], st)

    def test_visibility_along_table_ancestry(self):
        table = xml(wrap('<alternatives>' + simple() + '</alternatives>'))
        self.assertEqual(one(table)['qualifiedNumericFields'], 1)
        for tag in ('article', 'body', 'sec', 'alternatives'):
            with self.subTest(tag=tag):
                start = ('<' + tag).encode()
                hidden_table = table.replace(start, start + b' specific-use="hidden"', 1)
                self.assertEqual(one(hidden_table)['qualifiedNumericFields'], 0)

    def test_quantity_only_dish_identity(self):
        for label, count in [('100 g', 0), ('10–20 mg', 0), ('½ cup', 0),
                             ('2 tablespoons', 0), ('1 fluid ounce', 0),
                             ('125 mL', 0), ('7 grain soup', 1), ('100 g bean stew', 1)]:
            with self.subTest(label=label):
                self.assertEqual(one(xml(wrap(simple(s=label))))['qualifiedNumericFields'], count)

    def test_conflicting_caption_applies_only_to_its_table(self):
        for text in ('All values are per serving.', 'All values are percent daily value.',
                     'All values are reported per 50 g serving.',
                     'All values are expressed as mg per serving.',
                     'Measurements are expressed as percentages of the daily value.',
                     'All values reported as % of daily value.'):
            for placement in ('wrapper', 'table'):
                with self.subTest(text=text, placement=placement):
                    caption = '<caption><p>' + text + '</p></caption>'
                    table = wrap(simple(), meta=caption) if placement == 'wrapper' else wrap(
                        simple().replace('<table>', '<table>' + caption))
                    result = m.capture(xml(table + wrap(simple(hh='Sweet'), 2)), d, lambda: None)
                    first = result['t001']
                    self.assertEqual(first['qualifiedNumericFields'], 0)
                    cell = first['cells'][-1]
                    self.assertEqual(cell['axisDisposition'], 'held-conflicting-table-basis')
                    self.assertEqual(cell['nativeHeaderCells'], [[1, 2]])
                    self.assertNotIn('observation', cell)
                    self.assertEqual(result['t002']['qualifiedNumericFields'], 1)

    def test_context_does_not_supply_basis(self):
        raw = simple(h='Vitamin C (mg)')
        ctx = '<caption>Vitamin C per 100 g of food</caption>'
        o = one(xml('<p>Vitamin D and C contents per 100 g.</p>' + wrap(raw, meta=ctx)))
        self.assertFalse(o['qualifiedNumericFields'])
        self.assertFalse(one(xml(wrap(simple(hh='Arabic sweets'))))['qualifiedNumericFields'])
        o = one(xml(wrap(grouped().replace('Nutrient content per 100 g of food', 'Total % contribution'))))
        self.assertFalse(o['qualifiedNumericFields'])

    def test_bounded_physical_grid_and_unknown_markup(self):
        for raw in (grouped().replace('rowspan="2"', 'rowspan="4"'), grouped().replace('<td>tr.</td>', '<td colspan="2">tr.</td>'), simple().replace('<td>10</td>', '<td><xref ref-type="fn">10</xref></td>'), simple().replace('<td>10', '<td style="display:none">10'), simple().replace('Vitamin C (mg/100g)', '<xref>Vitamin C (mg/100g)</xref>')):
            o = one(xml(wrap(raw)))
            self.assertFalse(o['qualifiedNumericFields'])
            self.assertTrue(o['physicalCells'])

    def test_no_remote_no_clinical_no_articlewords_on_refusal(self):
        o = one(xml(wrap(simple()), auth=''))
        self.assertNotIn('Invented dish', json.dumps(o))
        self.assertFalse(o['articleLicenceVerified'])
        o = one(xml(wrap(simple())))
        self.assertTrue(all((o[x] == 0 for x in ('ingredientLinks', 'verifiedServings', 'crossTableLinks'))))
        self.assertFalse(o['public'])

    def test_original_only_guard_and_limits(self):
        with self.assertRaises(ValueError):
            m.capture(xml(wrap(simple())), 'other', lambda: None)
        with self.assertRaises(ValueError):
            m.capture(b'x' * (2 * 1024 * 1024 + 1), d, lambda: None)
        calls = []

        def no():
            calls.append(1)
            if len(calls) == 4:
                raise PermissionError
        with self.assertRaises(PermissionError):
            m.capture(xml(wrap(simple())), d, no)

    def test_no_scope_bypass_by_namespace_or_backmatter(self):
        b = xml('').replace(b'</article>', ('<back>' + wrap(simple()) + '</back></article>').encode())
        self.assertFalse(one(b)['cells'])
        b = xml(wrap(simple())).replace(b'<table-wrap ', b'<table-wrap xmlns="urn:foreign" ')
        self.assertFalse(one(b)['cells'])
        self.assertFalse(one(xml(wrap(simple(), meta='<object-id pub-id-type="doi">' + d + '.t001</object-id>', aid='T99')))['cells'])
if __name__ == '__main__':
    unittest.main()
