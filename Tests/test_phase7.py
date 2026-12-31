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
        for i,raw in enumerate([262,263,262,263,263,264],1):
            s=h.scan(PV_CH1=raw,ctlp_runStop=1,re_At=1)
            self.assert_off(h,s)
            self.assertEqual((s["ctlp_PV"],s["sensorInputStatus_CH1"],s["sensorPVRecoveryCount_CH1"]),
                             (261,7,i))
        s=h.scan(PV_CH1=264,ctlp_runStop=1)
        self.assertEqual((s["ctlp_PV"],s["sensorValue_pre"],s["systemMode"],s["ctlp_runStop"],
                          s["sensorPVRecoveryCount_CH1"],s["MV_CH1"]),(264,264,1,0,7,0))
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
        self.assertEqual((s["sensorPVRecoveryCount_CH1"],s["sensorPVGuardStatus_CH1"]),(0,2))
        s=h.scan(PV_CH1=1300)
        self.assertEqual((s["sensorPVRecoveryCount_CH1"],s["sensorPVGuardStatus_CH1"]),(0,2))
        s=h.scan(PV_CH1=-32766)
        self.assertEqual(s["sensorPVRecoveryCount_CH1"],0)
        s=h.scan(PV_CH1=260)
        self.assertEqual(s["sensorPVRecoveryCount_CH1"],1)

    def test_stable_high_never_implicitly_rebases(self):
        h=ScanHarness()
        h.scan(PV_CH1=260,ctlp_runStop=1,AT_ok=1)
        # Replay representative high raw values from the video. Repeated PDO
        # values can last longer than the entire confirmation window.
        for raw in [6014]*9 + [6190]*9 + [9936]*9 + [12926]*20 + [-32766]*8:
            s=h.scan(PV_CH1=raw,ctlp_runStop=1,re_At=1)
            self.assert_off(h,s)
            self.assertEqual((s["ctlp_PV"],s["sensorPVAcceptedRaw_CH1"],
                              s["sensorPVRecoveryCount_CH1"]),(260,260,0))
        self.assertGreater(s["debugVar"][74],0)
        for i in range(1,7):
            s=h.scan(PV_CH1=265)
            self.assert_off(h,s)
            self.assertEqual(s["sensorPVRecoveryCount_CH1"],i)
        s=h.scan(PV_CH1=265)
        self.assertEqual((s["ctlp_PV"],s["systemMode"],s["ctlp_runStop"],
                          s["sensorPVRecoveryCount_CH1"],s["MV_CH1"]),(265,1,0,7,0))

    def test_recovery_window_rejects_creeping_outside_fixed_reference(self):
        h=ScanHarness()
        h.scan(PV_CH1=265)
        h.scan(PV_CH1=1000)
        for raw,count in ((400,1),(450,2),(465,3),(466,0),(480,0),(500,0)):
            s=h.scan(PV_CH1=raw)
            self.assert_off(h,s)
            self.assertEqual(s["sensorPVAcceptedRaw_CH1"],265)
            self.assertEqual(s["sensorPVRecoveryCount_CH1"],count)
        # Candidate-to-candidate step is still checked inside the fixed window.
        h.scan(PV_CH1=65)
        s=h.scan(PV_CH1=465)
        self.assertEqual(s["sensorPVRecoveryCount_CH1"],1)
        self.assert_off(h,s)

    def test_manual_rebase_requires_stopped_fault_and_full_window(self):
        h=ScanHarness()
        h.scan(PV_CH1=260,ctlp_runStop=1,AT_ok=1)
        s=h.scan(sensorPVRebaseRequest_CH1=True)
        self.assertEqual(s["sensorPVRebaseStatus_CH1"],1)
        h.scan(PV_CH1=800)
        s=h.scan(sensorPVRebaseRequest_CH1=True,ctlp_runStop=1)
        self.assert_off(h,s)
        self.assertEqual(s["sensorPVRebaseStatus_CH1"],1)
        s=h.scan(sensorPVRebaseRequest_CH1=True)
        self.assert_off(h,s)
        self.assertEqual((s["debugVar"][71],s["debugVar"][76:81]),(260,[1,1,0,0,800]))
        self.assertFalse(s["sensorPVRebaseRequest_CH1"])
        for i in range(2,7):
            s=h.scan(PV_CH1=800,ctlp_runStop=1,re_At=1)
            self.assert_off(h,s)
            self.assertEqual(s["sensorPVRecoveryCount_CH1"],i)
        s=h.scan(PV_CH1=800,ctlp_runStop=1)
        self.assertEqual((s["ctlp_PV"],s["systemMode"],s["ctlp_runStop"],
                          s["sensorPVRebaseStatus_CH1"],s["MV_CH1"]),(800,1,0,2,0))
        self.assertFalse(s["controlScanPermit"])
        self.assertFalse(h.called("myDELTA_DT_PID_FB"))

    def test_manual_rebase_aborts_on_invalid_or_anchor_excursion(self):
        for invalid in (-32766,1001):
            h=ScanHarness()
            h.scan(PV_CH1=260)
            h.scan(PV_CH1=800)
            s=h.scan(sensorPVRebaseRequest_CH1=True)
            self.assertTrue(s["sensorPVRebaseActive_CH1"])
            s=h.scan(PV_CH1=invalid)
            self.assert_off(h,s)
            self.assertEqual((s["sensorPVRebaseStatus_CH1"],s["sensorPVRebaseActive_CH1"],
                              s["sensorPVAcceptedRaw_CH1"]),(3,False,260))
            for _ in range(9):
                s=h.scan(PV_CH1=800)
                self.assert_off(h,s)
                self.assertEqual(s["sensorPVRecoveryCount_CH1"],0)

    def test_local_recovery_window_cannot_be_shortened_below_60ms(self):
        h=ScanHarness()
        h.scan(PV_CH1=260)
        s=h.scan(sensorPVRecoveryScans_CH1=6)
        self.assert_off(h,s)
        self.assertEqual((s["sensorPVGuardStatus_CH1"],s["sensorInputStatus_CH1"]),(4,8))
        s=h.recover(sensorPVRecoveryScans_CH1=7)
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["sensorPVRecoveryCount_CH1"]),(1,0,7))

    def test_manual_confirmation_is_cancelled_by_invalid_control_configuration(self):
        h=ScanHarness()
        h.scan(PV_CH1=260)
        h.scan(PV_CH1=800)
        h.scan(sensorPVRebaseRequest_CH1=True)
        s=h.scan(myAlarmH_value=14000)
        self.assert_off(h,s)
        self.assertEqual((s["sensorPVRebaseStatus_CH1"],s["sensorPVRebaseActive_CH1"],
                          s["sensorPVAcceptedRaw_CH1"]),(3,False,260))

    def test_type_change_during_fault_cannot_bypass_reference(self):
        h=ScanHarness()
        h.scan(PV_CH1=260)
        h.scan(PV_CH1=-32766)
        for _ in range(10):
            s=h.scan(SENSORTYPE_CH1=20,PV_CH1=8000)
            self.assert_off(h,s)
            self.assertEqual((s["sensorPVGuardStatus_CH1"],s["sensorPVAcceptedRaw_CH1"],
                              s["sensorPVAcceptedType_CH1"]),(5,260,0))
        s=h.recover(SENSORTYPE_CH1=0,PV_CH1=265)
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["ctlp_PV"]),(1,0,265))

    def test_initial_fault_without_reference_requires_window(self):
        h=ScanHarness()
        s=h.scan(PV_CH1=-32766)
        self.assertFalse(s["sensorPVAcceptedKnown_CH1"])
        self.assert_off(h,s)
        for i in range(1,7):
            s=h.scan(PV_CH1=265)
            self.assert_off(h,s)
            self.assertFalse(s["sensorPVAcceptedKnown_CH1"])
            self.assertEqual(s["sensorPVRecoveryCount_CH1"],i)
        s=h.scan(PV_CH1=265)
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["ctlp_PV"]),(1,0,265))

    def test_bad_filter_rolls_back_the_raw_reference(self):
        h=ScanHarness()
        h.scan(PV_CH1=265)
        h.filter_override=15000
        s=h.scan(PV_CH1=400)
        self.assertEqual((s["sensorPVAcceptedRaw_CH1"],s["ctlp_PV"],s["systemMode"]),(265,265,2))
        h.filter_override=None
        s=h.scan(PV_CH1=500)
        self.assert_off(h,s)
        self.assertEqual(s["sensorPVRecoveryCount_CH1"],0)

    def test_latched_overtemperature_survives_spike_and_recovery(self):
        h=ScanHarness()
        h.alarm=1
        h.scan(PV_CH1=260,ctlp_runStop=1,AT_ok=1)
        h.alarm=0
        s=h.scan(PV_CH1=12938)
        self.assert_off(h,s,3)
        for _ in range(6):
            s=h.scan(PV_CH1=260,sensorPVRebaseRequest_CH1=True)
            self.assert_off(h,s,3)
            self.assertEqual(s["sensorPVRebaseStatus_CH1"],1)
        s=h.scan(PV_CH1=260)
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["MV_CH1"]),(1,0,0))

    def test_analog_step_disabled_but_error_recovery_still_required(self):
        h=ScanHarness()
        h.scan(SENSORTYPE_CH1=20,PV_CH1=100)
        s=h.scan(PV_CH1=10000)
        self.assertTrue(s["sensorInputValid_CH1"])
        self.assertFalse(s["sensorPVStepEnable_CH1"])
        h.scan(PV_CH1=-32766)
        for raw in (100,10000,100,10000,100,10000):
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
