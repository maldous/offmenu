import io, unittest
import pdfplumber
from offmenu.refresh.hoteit import _pdf as s

def textpdf(anchorX=20, identifier_x=None):
    # Invented PDF with vector cell borders and native machine-readable text, no clinical or human data.

    def page(num):
        xs = [20, 180, 340, 500, 660]
        ys = [700, 670, 640]
        ln = ['0.6 w']
        for x in xs:
            ln.append(f'{x} 640 m {x} 700 l S')
        for y in ys:
            ln.append(f'20 {y} m 660 {y} l S')

        def say(x, y, txt):
            esc = txt.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
            ln.append(f'BT /F1 8 Tf 1 0 0 1 {x} {y} Tm ({esc}) Tj ET')
        say(anchorX, 725, 'Table ' + str(num) + '. Total fibers, invented fixture content only.')
        for i, txt in enumerate(['Dish' if num == 1 else 'Sweet name', 'Fiber (g/100 g)', 'Vitamin C (mg/100 g)', 'Vitamin C %Daily Value']):
            say(xs[i] + 3, 680, txt)
        for i, txt in enumerate(['Example dish ' + str(num), '0.00', '0.25', '12']):
            say(xs[i] + 3, 650, txt)
        say(anchorX if identifier_x is None else identifier_x, 618, 'https://doi.org/10.1371/journal.pone.0312429.t00' + str(num))
        return ('\n'.join(ln) + '\n').encode()
    streams = [page(1), page(2)]
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Count 2 /Kids [3 0 R 6 0 R] >>']

    def pg(n):
        return f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 700 800] /Contents {n} 0 R /Resources << /Font << /F1 5 0 R >> >> >>'.encode()

    def st(b):
        return ('<< /Length ' + str(len(b)) + ' >>\nstream\n').encode() + b + b'endstream'
    objs.extend([pg(4), st(streams[0]), b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>', pg(7), st(streams[1])])
    b = bytearray(b'%PDF-1.4\n')
    idx = []
    for i, obj in enumerate(objs, 1):
        idx.append(len(b))
        b.extend(f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n')
    x = len(b)
    b.extend(f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n'.encode())
    for o in idx:
        b.extend(f'{o:010d} 00000 n \n'.encode())
    b.extend(f'trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n'.encode())
    return bytes(b)

def grid(names=('Dish', 'Fiber (g per 100 g)', 'Vitamin C (mg / 100 g)', 'Vit A % daily value'), vals=('Example', '3', '0', '1'), second=None):
    rows = [[dict(text=t, box=[i * 100, 0, (i + 1) * 100, 20]) for i, t in enumerate(names)], [dict(text=t, box=[i * 100, 20, (i + 1) * 100, 40]) for i, t in enumerate(vals)]]
    return s.project('t001', 1, {'rows': rows, 'ordinal': 1}, [], s.H(b'invented'), lambda: None)

class T(unittest.TestCase):

    def test_traces(self):
        self.assertEqual([s.scalar(q) for q in ('Tr', '<0.1', '7±2', '0.00', '2.00', '')], ['source-trace-not-zero', 'source-bound-not-point', 'other-documentary', 'reported-zero', 'reported-number', 'empty'])

    def test_axes(self):
        x = grid()
        self.assertEqual(x['qualifiedNumericFields'], 2)
        self.assertEqual(x['dispositions']['source-daily-value-or-percentage-not-amount'], 1)

    def test_no_alternate(self):
        for h in ('Fiber g/serving size', 'Fiber (g)', 'Protein (g/100g)', 'Fiber and vitamin C (mg /100g)', 'Fiber (g) 100g/per serving size', 'Vitamin C (mg and g/100g)', 'Fiber (100g/mg)', 'Vitamin C (100 g per mg)', 'Vitamin A (U/100 g)', 'Vitamin C (mg/100 g protein)', 'Fiber (g/100g dry matter)', 'Fiber (g/100g ± 2g)'):
            v = grid(names=('Dish', h, 'Other', 'Other'))
            self.assertEqual(v['qualifiedNumericFields'], 0, h)

    def test_hold_subject(self):
        self.assertEqual(grid(names=('Index', 'Fiber (g/100 g)', 'Another', 'Other'))['qualifiedNumericFields'], 0)

    def test_quantity_only_and_numbered_dish_names(self):
        for label, count in [('100 g', 0), ('2.5 mg', 0), ('2 tablespoons', 0),
                             ('1 fluid ounce', 0), ('7 grain soup', 2)]:
            with self.subTest(label=label):
                self.assertEqual(grid(vals=(label, '3', '0', '1'))['qualifiedNumericFields'], count)

    def test_foreign_side(self):
        pdfp = pdfplumber
        b = textpdf(665)
        with pdfp.open(io.BytesIO(b)) as pp:
            rs, stats = s.capture(pp, s.H(b), lambda: None)
        self.assertEqual(len(rs), 0)

    def test_aligned_caption_with_unaligned_identifier_is_held(self):
        body = textpdf(identifier_x=665)
        with pdfplumber.open(io.BytesIO(body)) as document:
            segments, pages = s.capture(document, s.H(body), lambda: None)
        self.assertFalse(segments)
        self.assertEqual([page['heldIndeterminate'] for page in pages], [1, 1])

    def test_full_pdf(self):
        pdfp = pdfplumber
        b = textpdf()
        with pdfp.open(io.BytesIO(b)) as pdf:
            rs, stats = s.capture(pdf, s.H(b), lambda: None)
        self.assertEqual([q['sourceTable'] for q in rs], ['t001', 't002'])
        self.assertEqual([q['qualifiedNumericFields'] for q in rs], [2, 2])
        self.assertEqual(len(stats), 2)
