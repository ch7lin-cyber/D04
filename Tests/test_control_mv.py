"""Phase 6: full-width arithmetic and saturation, no secondary scaling."""
import unittest
from test_sensor_chain import NORMALIZE, LIMITS, ScanHarness


class TestMVNormalize(unittest.TestCase):
    def test_full_dint_domain_boundaries(self):
        vectors=[(-2147483648,0,1),(-65536,0,1),(-32769,0,1),
                 (-32768,0,1),(-1,0,1),(0,0,0),(1,1,0),(999,999,0),
                 (1000,1000,0),(1001,1000,2),(32767,1000,2),
                 (32768,1000,2),(65534,1000,2),(2147483647,1000,2)]
        for raw,out,status in vectors:
            with self.subTest(raw=raw):
                s=NORMALIZE.run({"MV_IN":raw})
                self.assertEqual((s["MV_OUT"],s["Status"]),(out,status))


class TestMVLimitConfiguration(unittest.TestCase):
    def test_limit_validator_edges_and_priority(self):
        for low,high,status in [(0,1000,0),(0,0,0),(1000,1000,0),(-1,1000,1),
                                (1001,1000,1),(0,-1,2),(0,1001,2),(800,700,3),
                                (-1,1001,1)]:
            with self.subTest(low=low,high=high):
                s=LIMITS.run({"MV_MIN":low,"MV_MAX":high})
                self.assertEqual(s["Status"],status)

    def test_invalid_limits_stop_before_external_control(self):
        for field,bad,which,status in [("ctlp_MV1_L",-1,1,1),("ctlp_MV1_H",1001,1,2),
                                            ("ctlp_MV2_L",-1,2,1),("ctlp_MV2_H",1001,2,2)]:
            for mode,at in [(1,0),(1,1),(3,1)]:
                with self.subTest(field=field,mode=mode,at=at):
                    h=ScanHarness()
                    s=h.scan(**{field:bad},ctlp_runStop=mode,AT_ok=at)
                    self.assertEqual(s[f"controlMV{which}LimitStatus"],status)
                    self.assertFalse(s["controlMVLimitsValid"])
                    for name in ("myDELTA_DT_AT","myDELTA_DT_PID_FB","myCtest"):
                        self.assertFalse(h.called(name))
                    self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["DO_PIN"],s["doDecisionReason"]),(4,0,1,9))
                    self.assertEqual((s["MV_CH1"],s["MV_CH2"],s["MV_CH9"]),(0,0,0))
                    s=h.scan(**{field:0 if "_L" in field else 1000},ctlp_runStop=mode)
                    self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["MV_CH1"]),(1,0,0))
                    self.assertTrue(s["controlMVLimitsValid"])

    def test_invalid_limits_do_not_release_overtemp(self):
        h=ScanHarness();h.alarm=1
        s=h.scan(ctlp_runStop=1,AT_ok=1)
        self.assertEqual(s["systemMode"],3)
        h.alarm=0
        s=h.scan(PV_CH1=250,ctlp_MV1_H=1001)
        self.assertEqual((s["systemMode"],s["doDecisionReason"],s["MV_CH1"]),(3,3,0))
        s=h.scan(ctlp_MV1_H=1000)
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["MV_CH1"]),(1,0,0))


class TestControlMV(unittest.TestCase):

    def test_pid_ff_widened_sum_and_saturation(self):
        for a,b,wide,request,status in [(500,250,750,750,0),(900,300,1200,1000,2),
                                       (100,-200,-100,0,1),(32767,0,32767,1000,2),
                                       (-32768,0,-32768,0,1),(32767,-32768,-1,0,1),
                                       (32767,32767,65534,1000,2),(-32768,-32768,-65536,0,1)]:
            with self.subTest(pid=a,ff=b):
                h=ScanHarness()
                h.pid_mv=a;h.ff_mv=b
                s=h.scan(ctlp_runStop=1,AT_ok=1)
                self.assertEqual((s["controlMV1Wide"],s["ctlp_MV1"],s["controlMVStatus"]),(wide,request,status))
                self.assertEqual((s["MV_CH1"],s["MV_CH9"],s["MV_CH2"]),(request,request,0))

    def test_ctest_full_dint_range_saturates_without_conversion_overflow(self):
        for raw,request,status in [(500,500,0),(1200,1000,2),(-1,0,1),(32767,1000,2),
                                   (32768,1000,2),(-32769,0,1),(2147483647,1000,2),(-2147483648,0,1)]:
            with self.subTest(raw=raw):
                h=ScanHarness();h.ctest_mv=raw
                s=h.scan(ctlp_runStop=3)
                self.assertTrue(h.called("myCtest"))
                self.assertEqual((s["controlMV1Wide"],s["ctlp_MV1"],s["controlMVStatus"]),(raw,request,status))
                self.assertEqual((s["MV_CH1"],s["MV_CH9"],s["MV_CH2"]),(request,request,0))

    def test_pid_and_ff_use_direct_output_limits(self):
        for pid,ff,lo,hi,expected in [(800,0,0,800,800),(500,0,0,800,500),
                                       (700,200,0,800,800),(100,0,200,800,200),
                                       (0,0,200,800,0),(100,-200,200,800,0)]:
            with self.subTest(pid=pid,ff=ff,low=lo,high=hi):
                h=ScanHarness();h.pid_mv=pid;h.ff_mv=ff
                s=h.scan(ctlp_runStop=1,AT_ok=1,ctlp_MV1_H=hi,ctlp_MV1_L=lo)
                self.assertEqual((s["MV_CH1"],s["MV_CH9"],s["MV_CH2"]),(expected,expected,0))
                args=dict(h.calls)["myDELTA_DT_PID_FB"]
                self.assertEqual((args["PID_mv1_LimitHigh"],args["PID_mv1_LimitLow"]),(hi,lo))

    def test_ctest_and_at_use_direct_output_limits(self):
        h=ScanHarness();h.at_mv=800
        s=h.scan(ctlp_runStop=1,AT_ok=0,ctlp_MV1_H=800)
        self.assertTrue(h.called("myDELTA_DT_AT"))
        self.assertEqual(s["MV_CH1"],800)
        h.ctest_mv=2147483647
        s=h.scan(ctlp_runStop=3)
        self.assertEqual((s["controlMV1Wide"],s["ctlp_MV1"],s["MV_CH1"]),(2147483647,1000,800))

    def test_saturation_never_overrides_sensor_fault_or_overtemp(self):
        h=ScanHarness();h.pid_mv=32767;h.ff_mv=32767
        s=h.scan(ctlp_runStop=1,AT_ok=1,ctlp_MV1_H=800)
        self.assertEqual(s["MV_CH1"],800)
        s=h.scan(PV_CH1=-32768)
        self.assertFalse(h.called("myDELTA_DT_PID_FB"))
        self.assertEqual((s["controlMV1Wide"],s["controlMVStatus"],s["MV_CH1"],s["MV_CH9"],s["DO_PIN"]),(0,0,0,0,1))
        h=ScanHarness();h.pid_mv=32767;h.ff_mv=32767;h.alarm=1
        s=h.scan(ctlp_runStop=1,AT_ok=1)
        self.assertEqual((s["controlMVStatus"],s["systemMode"],s["MV_CH1"],s["MV_CH9"],s["DO_PIN"]),(2,3,0,0,1))

    def test_stop_clears_wide_request_and_saturation_status(self):
        h=ScanHarness();h.ctest_mv=2147483647
        h.scan(ctlp_runStop=3)
        s=h.scan(ctlp_runStop=0)
        self.assertEqual((s["controlMV1Wide"],s["controlMVStatus"],s["ctlp_MV1"],s["MV_CH1"],s["MV_CH9"]),(0,0,0,0,0))


if __name__=="__main__":
    unittest.main(verbosity=2)
