"""Run static and host tests; optionally write a Markdown evidence report.
Usage: python Tools/run_phase6_checks.py --report
This does not execute a PLC compiler, real FB libraries or physical hardware.
"""
import sys
import unittest
from pathlib import Path
from check_project_interfaces import audit, ROOT

class EvidenceResult(unittest.TextTestResult):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.outcomes={}
    def addSuccess(self,test):
        super().addSuccess(test)
        self.outcomes[test.id()]="PASS"
    def addFailure(self,test,err):
        super().addFailure(test,err)
        self.outcomes[test.id()]="FAIL"
    def addError(self,test,err):
        super().addError(test,err)
        self.outcomes[test.id()]="ERROR"
    def addSkip(self,test,reason):
        super().addSkip(test,reason)
        self.outcomes[test.id()]="SKIP"
    def addSubTest(self,test,subtest,err):
        super().addSubTest(test,subtest,err)
        if err is not None:self.outcomes[test.id()]="FAIL (subtest)"


def main():
    static=audit()
    suite=unittest.defaultTestLoader.discover(str(ROOT/"Tests"))
    result=unittest.TextTestRunner(verbosity=2,resultclass=EvidenceResult).run(suite)
    passed=sum(v=="PASS" for v in result.outcomes.values())
    report=["# D04 — Phase 7B host verification report","",
            "Scope: static CSV/ST check and actual exported local ST executed using the host subset interpreter. "
            "External FBs are explicit test doubles. PLC compilation and physical I/O are **not tested**.",
            "",f"**Host result: {passed}/{result.testsRun} PASS**","",
            "## Static interface audit","",
            "Check | Result","---|---:|",
            *[f"{label} | {static[key]}" for key,label in [
                ("csv_files","CSV files"),("local_blocks","Local CSV/ST pairs"),
                ("global_words","Unique global words"),("main_declarations","POU declarations"),
                ("debug_slots","End-of-scan debug slots"),
                ("local_call_sites","Local call sites"),("local_pin_bindings","Local pin bindings")]],
            "","Local binding directions and types checked. No external declaration verification implied.","",
            "## Individual host test groups","","| Test | Result |","|---|---|"]
    for name,outcome in sorted(result.outcomes.items()):
        report.append(f"| `{name}` | {outcome} |")
    report+=["","## PLC verification pending","","| Call | Library/type | Status |","|---|---|---|"]
    report += [f"| `{x['call']}` | `{x['type']}` | NOT TESTED on PLC |" for x in static["external_call_sites"]]
    report+=["", "Legacy local blocks not called by this task: "+", ".join(static["unused_local_blocks"])+".",
             "", "Run again with `python Tools/run_phase6_checks.py --report`.",""]
    if "--report" in sys.argv:
        path=ROOT/"Docs/PHASE7B_HOST_TEST_REPORT.md"
        path.write_text("\n".join(report),encoding="utf-8")
        print(path.relative_to(ROOT))
    return 0 if result.wasSuccessful() else 1

if __name__=="__main__":
    raise SystemExit(main())
