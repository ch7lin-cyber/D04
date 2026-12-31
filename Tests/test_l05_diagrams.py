"""Check the generated, editable Draw.io file against the current ST."""
import base64
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
import importlib.util
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("generate_l05_diagrams",ROOT/"Tools/generate_l05_diagrams.py")
GEN=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GEN)


class TestL05Diagrams(unittest.TestCase):
    def test_generated_pin_map_and_diagram_match_st(self):
        for path,expected in GEN.create().items():
            self.assertEqual(path.read_text(encoding="utf-8"),expected,str(path))
        self.assertEqual(len(GEN.calls_from_source()),19)

    def test_drawio_pages_and_graph_integrity(self):
        doc=ET.parse(GEN.DIAGRAM).getroot()
        pages=doc.findall("diagram")
        self.assertEqual(len(pages),7)
        self.assertEqual(len({p.get("id") for p in pages}),7)
        for page in pages:
            with self.subTest(page=page.get("name")):
                raw=zlib.decompress(base64.b64decode(page.text),wbits=-15).decode("ascii")
                model=ET.fromstring(urllib.parse.unquote(raw))
                root=model.find("root")
                ids={c.get("id") for c in root}
                self.assertEqual(len(ids),len(root))
                for c in root:
                    if c.get("edge")=="1":
                        self.assertIn(c.get("source"),ids)
                        self.assertIn(c.get("target"),ids)
                    if c.get("vertex")=="1":
                        geo=c.find("mxGeometry")
                        x,y,w,h=(float(geo.get(k)) for k in ("x","y","width","height"))
                        self.assertGreaterEqual(x,0)
                        self.assertGreaterEqual(y,0)
                        self.assertLessEqual(x+w,float(model.get("pageWidth")))
                        self.assertLessEqual(y+h,float(model.get("pageHeight")))


if __name__=="__main__":
    unittest.main(verbosity=2)
