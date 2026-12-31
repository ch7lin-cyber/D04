"""Static audit checks all CSV/ST pairs and local call-site pin contracts."""
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"Tools"))
from check_project_interfaces import audit, compatible


class TestProjectInterfaces(unittest.TestCase):
    def test_all_csv_st_interfaces(self):
        report=audit()
        self.assertEqual(report["local_call_sites"],17)
        self.assertEqual(report["local_pin_bindings"],107)
        self.assertEqual(len(report["external_call_sites"]),7)
        self.assertEqual(report["global_words"],73)
        self.assertEqual(report["debug_slots"],81)

    def test_static_audit_rejects_implicit_narrowing_and_wrong_types(self):
        decls={"wide":{"Type":"DINT"},"narrow":{"Type":"INT"},"flag":{"Type":"BOOL"}}
        for value,expected,writable in [("wide","INT",True),("wide","INT",False),
                                          ("narrow","DINT",False),("flag","INT",False),
                                          ("100000","INT",False),("TRUE","UINT",False),("1","INT",True)]:
            with self.subTest(value=value,expected=expected,writable=writable):
                with self.assertRaises(AssertionError):
                    compatible(value,expected,decls,"test",writable=writable)


if __name__=="__main__":
    unittest.main(verbosity=2)
