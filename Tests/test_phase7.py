"""Phase 7: execute exported ST for PV plausibility and controller ownership."""
import unittest
from test_sensor_chain import ScanHarness, GUARD


class TestPVPlausibility(unittest.TestCase):
    def assert_off(self,h,s,mode=2):
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["MV_CH1"],
                          s["MV_CH2"],s["MV_CH9"],s["DO_PIN"]),(mode,0,0,0,0,1))
        self.assertFalse(s["controlScanPermit"])
        self.assertFalse(h.called("FN_sensorLPF"))
        for name in ("myDELTA_DT_PID_FB","myDELTA_DT_AT","myCtest","FN_FFcontrol_Linear"):
            self.assertFalse(h.called(name))

    def test_plc_observed_spike_then_disconnection(self):
        h=ScanHarness()
        h.scan(PV_CH1=261,ctlp_runStop=1,AT_ok=1)
        s=h.scan(PV_CH1=12938)
        self.assert_off(h,s)
        self.assertEqual((s["sensorRawPV_CH1"],s["ctlp_PV"],s["sensorInputStatus_CH1"],
                          s["sensorPVGuardStatus_CH1"],s["sensorPVGuardDelta_CH1"]),
                         (12938,261,6,2,12677))
        s=h.scan(PV_CH1=-32766)
        self.assert_off(h,s)
        self.assertEqual((s["ctlp_PV"],s["sensorInputStatus_CH1"],s["sensorPVRecoveryCount_CH1"]),
                         (261,1,0))
        for i,raw in enumerate([262,263],1):
            s=h.scan(PV_CH1=raw,ctlp_runStop=1,re_At=1)
            self.assert_off(h,s)
            self.assertEqual((s["ctlp_PV"],s["sensorInputStatus_CH1"],s["sensorPVRecoveryCount_CH1"]),
                             (261,7,i))
        s=h.scan(PV_CH1=264,ctlp_runStop=1)
        self.assertEqual((s["ctlp_PV"],s["sensorValue_pre"],s["systemMode"],s["ctlp_runStop"],
                          s["sensorPVRecoveryCount_CH1"],s["MV_CH1"]),(264,264,1,0,3,0))
        self.assertFalse(h.called("FN_sensorLPF"))
        self.assertFalse(s["controlScanPermit"])
        s=h.scan()
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["MV_CH1"]),(1,0,0))
        self.assertTrue(s["controlScanPermit"])
        self.assertEqual(s["debugVar"][72:75],[12938,12677,1])
        s=h.scan(ctlp_runStop=1)
        self.assertTrue(h.called("myDELTA_DT_PID_FB"))

    def test_both_step_directions_and_boundary(self):
        for delta in (-201,-200,200,201):
            with self.subTest(delta=delta):
                h=ScanHarness()
                h.scan(PV_CH1=500)
                s=h.scan(PV_CH1=500+delta)
                self.assertEqual(s["sensorPVGuardDelta_CH1"],delta)
                self.assertEqual(s["sensorInputValid_CH1"],abs(delta)<=200)
                if abs(delta)>200:self.assert_off(h,s)

    def test_recovery_count_restarts_on_second_jump_or_bad_word(self):
        h=ScanHarness()
        h.scan(PV_CH1=260)
        h.scan(PV_CH1=1300)
        s=h.scan(PV_CH1=260)
        self.assertEqual(s["sensorPVRecoveryCount_CH1"],1)
        s=h.scan(PV_CH1=1300)
        self.assertEqual(s["sensorPVRecoveryCount_CH1"],1)
        s=h.scan(PV_CH1=1300)
        self.assertEqual(s["sensorPVRecoveryCount_CH1"],2)
        s=h.scan(PV_CH1=-32766)
        self.assertEqual(s["sensorPVRecoveryCount_CH1"],0)
        s=h.scan(PV_CH1=260)
        self.assertEqual(s["sensorPVRecoveryCount_CH1"],1)

    def test_stable_high_rebases_only_after_three_and_never_restarts(self):
        h=ScanHarness()
        h.scan(PV_CH1=260,ctlp_runStop=1,AT_ok=1)
        s=h.scan(PV_CH1=12938)
        self.assert_off(h,s)
        h.alarm=1
        for _ in range(2):
            s=h.scan()
            self.assert_off(h,s)
        s=h.scan()
        self.assertEqual((s["ctlp_PV"],s["ctlp_DO"],s["ctlp_runStop"],s["MV_CH1"]),(12938,1,0,0))
        self.assertFalse(h.called("myDELTA_DT_PID_FB"))
        # An explicit Run while the accepted high PV asserts Alarm is stopped in same scan.
        s=h.scan(ctlp_runStop=1)
        self.assertEqual((s["systemMode"],s["MV_CH1"],s["MV_CH9"],s["controlStageOwner"]),(3,0,0,0))

    def test_latched_overtemperature_survives_spike_and_recovery(self):
        h=ScanHarness()
        h.alarm=1
        h.scan(PV_CH1=260,ctlp_runStop=1,AT_ok=1)
        h.alarm=0
        s=h.scan(PV_CH1=12938)
        self.assert_off(h,s,3)
        s=h.scan(PV_CH1=260)
        self.assert_off(h,s,3)
        s=h.scan()
        self.assert_off(h,s,3)
        s=h.scan()
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["MV_CH1"]),(1,0,0))

    def test_analog_step_disabled_but_error_recovery_still_required(self):
        h=ScanHarness()
        h.scan(SENSORTYPE_CH1=20,PV_CH1=100)
        s=h.scan(PV_CH1=10000)
        self.assertTrue(s["sensorInputValid_CH1"])
        self.assertFalse(s["sensorPVStepEnable_CH1"])
        h.scan(PV_CH1=-32766)
        for raw in (100,10000):
            s=h.scan(PV_CH1=raw)
            self.assertEqual(s["sensorInputStatus_CH1"],7)
        s=h.scan(PV_CH1=5000)
        self.assertTrue(s["sensorInputValid_CH1"])
        self.assertEqual(s["ctlp_PV"],5000)

    def test_dint_delta_no_overflow_and_bad_configuration(self):
        for step,scans in [(0,3),(-1,3),(200,0),(200,1)]:
            s=GUARD.run({"PV_IN":32767,"acceptedPV":-32768,"acceptedKnown":True,
                         "inputValid":True,"stepLimit":step,"recoveryScans":scans})
            self.assertEqual((s["deltaPV"],s["Status"],s["accepted"]),(65535,4,False))
        s=GUARD.run({"PV_IN":32767,"acceptedPV":-32768,"acceptedKnown":True,"inputValid":True})
        self.assertEqual((s["deltaPV"],s["Status"],s["accepted"]),(65535,2,False))


class TestControllerStageOwner(unittest.TestCase):
    def stage(self,h,name,pin):
        return dict(h.calls)[name][pin]

    def test_owner_reinitializes_only_on_path_entry(self):
        h=ScanHarness()
        s=h.scan(ctlp_runStop=3,ctlp_stage=3)
        self.assertEqual(self.stage(h,"myCtest","C_test_stage"),1)
        self.assertEqual(s["controlStageOwner"],3)
        h.scan()
        self.assertEqual(self.stage(h,"myCtest","C_test_stage"),3)
        s=h.scan(ctlp_runStop=1,AT_ok=1)
        self.assertEqual(self.stage(h,"myDELTA_DT_PID_FB","PID_stage"),1)
        self.assertEqual(s["controlStageOwner"],2)
        h.scan()
        self.assertEqual(self.stage(h,"myDELTA_DT_PID_FB","PID_stage"),3)
        s=h.scan(ctlp_runStop=0)
        self.assertEqual((s["ctlp_stage"],s["controlStageOwner"],s["ctlp_FF_MV"]),(1,0,0))
        s=h.scan(ctlp_runStop=1)
        self.assertEqual(self.stage(h,"myDELTA_DT_PID_FB","PID_stage"),1)

    def test_re_at_from_ctest_and_transition_to_pid(self):
        h=ScanHarness()
        h.scan(ctlp_runStop=3)
        s=h.scan(re_At=1)
        self.assertEqual((s["ctlp_runStop"],s["AT_ok"],s["controlStageOwner"],s["re_At"]),(1,0,1,0))
        self.assertEqual(self.stage(h,"myDELTA_DT_AT","AT_stage"),1)
        self.assertFalse(h.called("myCtest"))
        h.at_finished=True
        s=h.scan()
        self.assertEqual((s["AT_ok"],s["ctlp_stage"]),(1,1))
        s=h.scan()
        self.assertEqual(self.stage(h,"myDELTA_DT_PID_FB","PID_stage"),1)
        self.assertEqual(s["controlStageOwner"],2)

    def test_ff_zero_on_stop_ctest_fault_and_overtemp(self):
        for changes in [{"ctlp_runStop":0},{"ctlp_runStop":3},{"PV_CH1":12938}]:
            with self.subTest(changes=changes):
                h=ScanHarness()
                h.ff_mv=50
                s=h.scan(ctlp_runStop=1,AT_ok=1)
                self.assertEqual(s["ctlp_FF_MV"],50)
                s=h.scan(**changes)
                self.assertEqual(s["ctlp_FF_MV"],0)
        h=ScanHarness()
        h.ff_mv=50
        h.alarm=1
        s=h.scan(ctlp_runStop=1,AT_ok=1)
        self.assertEqual((s["ctlp_FF_MV"],s["controlMV1Wide"],s["controlStageOwner"],
                          s["ctlp_stage"],s["systemMode"],s["MV_CH1"]),(0,550,0,1,3,0))
        self.assertFalse(s["controlScanPermit"])
