"""Aynı işlev ya da sınıf iki yerde yazılmasın: gövdesi birebir aynı olanlar (en az 4 satır) burada yakalanır.
Test kalırsa: ortak olanı bir yere alın (bkz. CLAUDE.md, "Önce var mı diye bak"), ikinci kopyayı silin."""
import ast
import pathlib
import unittest

KOK = pathlib.Path(__file__).resolve().parents[1]


def kopyalar(dosyalar):
    G = {}
    for f in dosyalar:
        for n in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                g = n.body[1:] if ast.get_docstring(n) else n.body
                if g and g[-1].end_lineno - g[0].lineno >= 3:
                    G.setdefault('|'.join(ast.dump(x) for x in g), []).append(f'{f.name}:{n.lineno} {n.name}')
    return [v for v in G.values() if len(v) > 1]


class Tekrar(unittest.TestCase):
    def test_ayni_govde_iki_yerde_yok(self):
        self.assertEqual(kopyalar(sorted(KOK.glob('*.py'))), [])


if __name__ == '__main__':
    unittest.main()
