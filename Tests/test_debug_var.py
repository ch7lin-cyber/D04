"""Execute the actual ST diagnostic tail and check it is a final copy only."""
import re
import unittest
from pathlib import Path
from test_sensor_chain import ScanHarness, APP

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "Docs/DEBUG_VAR_MAP.md"


class TestDebugSnapshot(unittest.TestCase):
    def assert_snapshot(self, state):
        entries = re.findall(r"^\| (\d+) \| `(\w+)` \| (\w+) \|$", DOC.read_text(), re.M)
        self.assertEqual([int(i) for i,_,_ in entries], list(range(76)))
        self.assertEqual(len(state["debugVar"]),76)
        for i,name,kind in entries:
            self.assertEqual(APP.decls[name]["Type"],kind)
            self.assertEqual(state["debugVar"][int(i)],int(state[name]),name)

    def test_j_type_stop_and_recovery_after_sensor_fault(self):
        h=ScanHarness()
        s=h.scan(SENSORTYPE_CH1=1,PV_CH1=253,ctlp_runStop=0)
        self.assert_snapshot(s)
        self.assertEqual(s["debugVar"][:20],
            [0,1,1,1,253,253,253,500,0,0,-1000,12000,0,0,0,1,0,1,1,0])
        self.assertEqual(s["debugVar"][25],65535) # UINT must not wrap to -1
        # A deliberately stale snapshot must not control anything.
        s=h.scan(PV_CH1=-32768,ctlp_runStop=1,debugVar=[999]*76)
        self.assert_snapshot(s)
        self.assertEqual((s["debugVar"][0],s["debugVar"][1],s["debugVar"][4],
                          s["debugVar"][8],s["debugVar"][9]),(0,2,-32768,0,1))
        s=h.recover(PV_CH1=260)
        self.assert_snapshot(s)
        self.assertEqual((s["debugVar"][0],s["debugVar"][1],s["debugVar"][6]),(0,1,260))

    def test_full_width_and_final_output_not_pre_control_request(self):
        h=ScanHarness()
        h.ctest_mv=100000
        s=h.scan(ctlp_runStop=3)
        self.assert_snapshot(s)
        self.assertEqual((s["debugVar"][39],s["debugVar"][40],s["debugVar"][42],
                          s["debugVar"][8],s["debugVar"][55]),(100000,1000,2,1000,1000))
        h.alarm=1
        s=h.scan()
        self.assert_snapshot(s)
        self.assertEqual((s["debugVar"][1],s["debugVar"][0],s["debugVar"][8],s["debugVar"][9]),(3,0,0,1))

    def test_apply_snapshot_matches_new_configuration(self):
        h=ScanHarness()
        h.scan()
        s=h.scan(sensorConfigApply_CH1=True,sensorConfigReqType_CH1=1,
                 sensorConfigReqSV_CH1=1300,sensorConfigReqAlarmH_CH1=1750,
                 sensorConfigReqAlarmL_CH1=100)
        self.assert_snapshot(s)
        self.assertEqual((s["debugVar"][3],s["debugVar"][7],s["debugVar"][24],
                          s["debugVar"][25],s["debugVar"][27]),(1,1300,1,0,0))
        s=h.scan()
        self.assert_snapshot(s)
        self.assertEqual((s["debugVar"][24],s["debugVar"][25]),(0,0))
