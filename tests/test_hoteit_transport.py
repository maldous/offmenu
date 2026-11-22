import io, unittest
from email.message import Message
from offmenu.refresh.hoteit import transport as m

class R:

    def __init__(self, b=b'<test/>', heads=(), mime='application/xml', code=200):
        self.status = code
        self.headers = Message()
        self.headers['Content-Type'] = mime
        self.s = io.BytesIO(b)
        self.i = 0
        for k, v in heads:
            self.headers[k] = v

    def read(self, n):
        self.i += 1
        return self.s.read(n)

class T(unittest.TestCase):

    def test_fixed(self):
        r = R(heads=[('Content-Length', '7')])
        b, h = m.receive(r, lambda: None)
        self.assertEqual((len(b), h['declaredLength']), (7, 7))
        b, h = m.receive(R(heads=[('Transfer-Encoding', 'chunked')]), lambda: None)
        self.assertEqual(len(b), 7)

    def test_no_body_redirect_or_wrong(self):
        for r in (R(code=301), R(mime='text/html'), R(heads=[('Content-Encoding', 'gzip')]), R(heads=[('Content-Length', '88'), ('Content-Length', '88')])):
            with self.assertRaises(ValueError):
                m.receive(r, lambda: None)
            self.assertEqual(r.i, 0)

    def test_cap(self):
        old = m.CAP
        m.CAP = 6
        try:
            r = R()
            self.assertRaises(ValueError, m.receive, r, lambda: None)
            self.assertEqual(r.s.tell(), 6)
            self.assertRaises(ValueError, m.receive, R(heads=[('Content-Length', '3'), ('Transfer-Encoding', 'chunked')]), lambda: None)
        finally:
            m.CAP = old

    def test_withdraw(self):
        r = R()
        i = [0]

        def guard():
            i[0] += 1
            if i[0] == 2:
                raise ValueError('withdrawn')
        self.assertRaises(ValueError, m.receive, r, guard)
        self.assertEqual(r.i, 0)

    def test_no_binary_without_fixed_file(self):
        self.assertRaises(ValueError, m.receive, R(mime='application/octet-stream'), lambda: None)
        self.assertEqual(len(m.receive(R(mime='application/octet-stream', heads=[('Content-Disposition', 'attachment; filename="journal.pone.0312429.xml"')]), lambda: None)[0]), 7)

    def test_filename_closure(self):
        for bad in ('"journal.pone.0312429.xml', 'journal.pone.0312429.xml"'):
            r = R(mime='application/octet-stream', heads=[('Content-Disposition', 'attachment; filename=' + bad)])
            self.assertRaises(ValueError, m.receive, r, lambda: None)
            self.assertEqual(r.i, 0)

    def test_cancel_during_connect_no_get(self):
        from unittest.mock import patch
        state = {'expired': False, 'requests': 0}

        class C:

            def __init__(self, *a, **kw):
                self.sock = None

            def connect(self):
                self.sock = object()
                state['expired'] = True

            def request(self, *a, **kw):
                state['requests'] += 1

            def close(self):
                self.sock = None

        def guard():
            if state['expired']:
                raise ValueError('withdrawn during TLS handshake')
        with patch.object(m.http.client, 'HTTPSConnection', C), patch.object(m.ssl, 'create_default_context', return_value=object()):
            self.assertRaises(ValueError, m.get, guard)
        self.assertEqual(state['requests'], 0)
if __name__ == '__main__':
    unittest.main()
