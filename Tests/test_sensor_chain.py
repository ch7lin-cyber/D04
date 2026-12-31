"""Host tests for the actual L03/L04 ST and all of the L05 scan.

External DLL/Library blocks (LPF, PID, AT, FF, Alarm, Logic, Ctest)
are explicit test doubles. The tests verify call eligibility, state
transitions and wiring, not those external algorithms or PLC timing.
"""
import unittest

from test_pwm_chain import Program, CALLS as PWM_CALLS

AI = Program("SVC_AnalogInput.csv", "SVC_AnalogInput.txt")
RANGE = Program("SVC_AnalogInputConfig.csv", "SVC_AnalogInputConfig.txt")
GUARD = Program("FB_/FB_PVPlausibility.CSV", "FB_/FB_PVPlausibility.txt")
TYPE = Program("FB_/FB_sensorTypeCheck.CSV", "FB_/FB_sensorTypeCheck.txt")
CLAMP = Program("FN/FN_MAX_min.CSV", "FN/FN_MAX_min.txt")
DO = Program("SVC_DO_Output.csv", "SVC_DO_Output.txt")
LIMITS = Program("FN/FN_ValidateMVLimits.csv", "FN/FN_ValidateMVLimits.txt")
NORMALIZE = Program("FN/FN_ControlMV_Normalize.csv", "FN/FN_ControlMV_Normalize.txt")
CONFIG = Program("FB_/FB_ValidateControlConfig.CSV", "FB_/FB_ValidateControlConfig.txt")
APP = Program("POU_QS5_1.CSV", "POU_QS5_1.txt", include_globals=True)

# DTDM04 chapter 3 expected bounds (low, high), by manual's type code.
TYPE_BOUNDS = {
    0: (-2000, 13000), 1: (-1000, 12000), 2: (-2000, 4000),
    3: (0, 6000), 4: (-2000, 13000), 5: (0, 17000), 6: (0, 17000),
    7: (1000, 18000), 8: (-2000, 8500), 9: (-2000, 5000),
    10: (-1500, 8000), 11: (0, 23000), 12: (0, 23000),
    13: (-200, 4000), 14: (-2000, 8500), 15: (-2000, 8500),
    16: (-800, 3000), 17: (-500, 1500),
    18: (-1999, 19999), 19: (-1999, 19999), 20: (-1999, 19999),
    21: (-1999, 19999), 22: (-1999, 19999),
}
UNKNOWN_TYPES = (23, 24, 30, 65535)


class Stub:
    def __init__(self, name, inputs, outputs, inouts, handler, log):
        self.name = name
        self.inputs = set(inputs.split())
        self.outputs = set(outputs.split())
        self.inouts = set(inouts.split())
        self.handler = handler
        self.log = log

    def run(self, args):
        self.log.append((self.name, dict(args)))
        result = self.handler(args)
        assert set(result) == self.outputs | self.inouts, (self.name, result)
        return result


class ScanHarness:
    def __init__(self):
        self.env = {}
        self.calls = []
        self.alarm = 0
        self.logic_override = None
        self.pid_mv = 500
        self.ff_mv = 0
        self.ctest_mv = 200
        self.at_mv = 400
        self.filter_override = None
        self.at_finished = False
        self.blocks = {**PWM_CALLS,
                       "myAnalogInput_CH1": AI, "myAnalogInputConfigActive_CH1": RANGE,
                       "mySensorTypeCheck": TYPE, "myPVPlausibility_CH1": GUARD, "FN_MAX_min": CLAMP,
                       "myDO_Output": DO, "myControlConfigActive_CH1": CONFIG,
                       "myAnalogInputConfigReq_CH1": RANGE, "myControlConfigReq_CH1": CONFIG,
                       "myAnalogInputConfigApply_CH1": RANGE, "FN_ControlMV_Normalize": NORMALIZE, "FN_ValidateMVLimits": LIMITS}
        self.install_stubs()

    def stub(self, name, inputs, outputs, inouts, handler):
        self.blocks[name] = Stub(name, inputs, outputs, inouts, handler, self.calls)

    def install_stubs(self):
        self.stub("FN_sensorLPF", "sensorValueNewIn sensorLPF_alpha",
                  "sensorLPF_ValueCal", "sensorValue_pre", self.filter)
        self.stub("myDELTA_DT_AT",
                  "AT_controlAction SV PV AT_sv_ratio AT_pb_ratio AT_ti_ratio AT_mv1_limitHigh AT_mv2_limitHigh AT_disCompSwitch",
                  "AT_pid_pb AT_pid_ti AT_pid_td AT_pid_alpha AT_pid_beta AT_pid_gamma AT_pid_ipreload MV1 MV2",
                  "AT_stage", self.at)
        self.stub("myDELTA_DT_PID_FB",
                  "PID_controlAction PID_mode SV PV PID_deadBand PID_D_limitGate PID_stableRange PID_PB PID_TI PID_TD PID_cPB PID_cTI PID_cTD PID_mv1_LimitHigh PID_mv1_LimitLow PID_mv2_LimitHigh PID_mv2_LimitLow PID_alpha PID_beta PID_gamma PID_PDOF PID_period PID_disCompSwitch",
                  "MV1 MV2 PID_err PID_sv2DOF PID_I_preload", "PID_stage",
                  lambda a: {"PID_stage":3, "MV1": self.pid_mv, "MV2": 600,
                             "PID_err":a["SV"]-a["PV"], "PID_sv2DOF":a["SV"], "PID_I_preload":0})
        self.stub("FN_FFcontrol_Linear",
                  "ct_FFGain ct_FFGainBase ct_FF_sv ct_FF_svBase", "ct_FF_mv", "",
                  lambda a: {"ct_FF_mv":self.ff_mv})
        self.stub("myCtest", "SV PV", "ff_pwm ff_offset error pidOutput MV1",
                  "C_test_stage C_test_count",
                  lambda a: {"C_test_stage":3, "C_test_count":a["C_test_count"]+1,
                             "ff_pwm":0, "ff_offset":0,"error":0,"pidOutput":0,"MV1":self.ctest_mv})
        self.stub("myAlarm", "PV SV alarmMode alarmH_value alarmL_value alarmClear alarmFunctionOption",
                  "alarmPeakH alarmPeakL alarmOutput", "",
                  lambda a: {"alarmPeakH":a["PV"],"alarmPeakL":a["PV"],"alarmOutput":self.alarm})
        self.stub("myLogic",
                  "input1 input2 input3 input4 input1_revEN input2_revEN input3_revEN input4_revEN logic_type logic_resultOut_rev",
                  "logic_result", "", lambda a: {"logic_result":a["input1"] if self.logic_override is None else self.logic_override})

    def filter(self, args):
        # Test double only: intentional average makes a raw error potentially
        # disappear, which is why the real APP must never call it on bad input.
        value = (args["sensorValueNewIn"] + args["sensorValue_pre"]) // 2
        if self.filter_override is not None:
            value = self.filter_override
        return {"sensorLPF_ValueCal":value,"sensorValue_pre":value}

    def at(self, args):
        return {"AT_stage":4 if self.at_finished else 3,
                "AT_pid_pb":100, "AT_pid_ti":200, "AT_pid_td":300,
                "AT_pid_alpha":45,"AT_pid_beta":100,"AT_pid_gamma":30,
                "AT_pid_ipreload":0,"MV1":self.at_mv,"MV2":100}

    def scan(self, **overrides):
        self.calls.clear()
        if not self.env:
            self.env = {"PV_CH1":250, "SENSORTYPE_CH1":0,
                        "ctlp_SV":500, "ctlp_MV2_H":1000,
                        "ctlp_stage":1}
        self.env = APP.run({**self.env, **overrides}, self.blocks)
        return self.env

    def recover(self, **overrides):
        for _ in range(3):
            state=self.scan(**overrides)
        return state

    def called(self, name):
        return any(k == name for k, _ in self.calls)


class TestSensorService(unittest.TestCase):
    def test_raw_word_preservation_and_boundary(self):
        for pv in [-32768,-32767,-32701,-32700,-32699,-200,0,1300,32767]:
            with self.subTest(pv=pv):
                r=AI.run({"PV_IN":pv,"sensorType_IN":65535})
                self.assertEqual((r["PV_OUT"],r["sensorType_OUT"]),(pv,65535))
                self.assertEqual((r["dataValid"],r["Status"]),(pv > -32700,0 if pv > -32700 else 1))

    def test_type_lookup_all_dtdm04_codes(self):
        for sensor, bounds in TYPE_BOUNDS.items():
            with self.subTest(sensor=sensor):
                r=RANGE.run({"sensorType":sensor})
                self.assertEqual((r["temperatureBtmLimit"],r["temperatureTopLimit"],r["Status"]),
                                 (bounds[0],bounds[1],0))
        for sensor in UNKNOWN_TYPES:
            r=RANGE.run({"sensorType":sensor})
            self.assertEqual((r["temperatureBtmLimit"],r["temperatureTopLimit"],r["Status"]),(0,0,1))

    def test_type_change_is_not_a_latched_reset(self):
        for known,old,new,expected in [(False,0,2,False),(True,0,0,False),
                                        (True,0,2,True),(True,2,2,False),(True,0,65535,True)]:
            self.assertEqual(TYPE.run({"previousKnown":known,"SensorTypePre":old,"SensorType":new})["typeChanged"],expected)


class TestInputToOutput(unittest.TestCase):
    def assert_off(self, s):
        self.assertEqual((s["MV_CH1"],s["MV_CH2"],s["MV_CH9"],s["MV_CH1_pre"],s["MV_CH2_pre"]), (0,0,0,0,0))

    def assert_no_control(self, h):
        for name in ["myDELTA_DT_PID_FB","myDELTA_DT_AT","FN_FFcontrol_Linear","myCtest"]:
            self.assertFalse(h.called(name),name)

    def test_normal_pid_calls_filter_and_mirrors(self):
        h=ScanHarness()
        s=h.scan(ctlp_runStop=1,AT_ok=1)
        self.assertFalse(h.called("FN_sensorLPF"))
        self.assertTrue(h.called("myDELTA_DT_PID_FB"))
        self.assertEqual((s["ctlp_PV"],s["sensorInputValid_CH1"],s["MV_CH1"],s["MV_CH9"],s["MV_CH2"]),(250,True,500,500,0))
        s=h.scan(PV_CH1=350)
        self.assertTrue(h.called("FN_sensorLPF"))
        self.assertEqual(s["ctlp_PV"],300)
        self.assertTrue(h.called("myDELTA_DT_PID_FB"))
        self.assertEqual(s["MV_CH2"],0)

    def test_raw_errors_skip_every_control_path(self):
        for run, at_ok in [(1,0),(1,1),(3,1)]:
            for code in [-32768,-32700]:
                with self.subTest(run=run,at_ok=at_ok,code=code):
                    h=ScanHarness()
                    h.scan(ctlp_runStop=run,AT_ok=at_ok)
                    s=h.scan(PV_CH1=code,re_At=1,ctlp_MV1=900,ctlp_MV2=900)
                    self.assertEqual((s["sensorRawPV_CH1"],s["sensorInputStatus_CH1"],s["systemMode"],s["ctlp_PV"]),
                                     (code,1,2,250))
                    self.assertFalse(s["sensorInputValid_CH1"])
                    self.assertFalse(h.called("FN_sensorLPF"))
                    self.assertFalse(h.called("myAlarm"))
                    self.assert_no_control(h)
                    self.assert_off(s)
                    self.assertEqual((s["ctlp_runStop"],s["re_At"]),(0,0))

    def test_recovery_requires_explicit_run_and_reseeds_filter(self):
        h=ScanHarness()
        h.scan(ctlp_runStop=1,AT_ok=1)
        h.scan(PV_CH1=-32768)
        s=h.recover(PV_CH1=600,ctlp_runStop=1,re_At=1)
        self.assertEqual((s["ctlp_PV"],s["sensorValue_pre"],s["systemMode"],s["ctlp_runStop"],s["re_At"]),(600,600,1,0,0))
        self.assertFalse(h.called("FN_sensorLPF"))
        self.assert_no_control(h)
        self.assert_off(s)
        s=h.scan()
        self.assert_no_control(h)
        self.assert_off(s)
        s=h.scan(ctlp_runStop=1)
        self.assertTrue(h.called("myDELTA_DT_PID_FB"))
        self.assertEqual(s["MV_CH1"],500)

    def test_type_change_stops_and_invalidates_tuning(self):
        h=ScanHarness()
        h.scan(ctlp_runStop=1,AT_ok=1)
        s=h.scan(SENSORTYPE_CH1=2,PV_CH1=500,re_At=1)
        self.assertTrue(s["sensorTypeChanged_CH1"])
        self.assertEqual((s["ctlp_PV"],s["sensorValue_pre"],s["AT_ok"],s["ctlp_runStop"],s["ctlp_stage"]),(500,500,0,0,1))
        self.assert_no_control(h)
        self.assert_off(s)
        s=h.scan()
        self.assertFalse(s["sensorTypeChanged_CH1"])
        self.assert_off(s)
        s=h.scan(ctlp_runStop=1)
        self.assertTrue(h.called("myDELTA_DT_AT"))
        self.assertEqual(s["MV_CH1"],400)

    def test_all_sensor_ranges_inclusive_boundaries(self):
        for sensor, (low, high) in TYPE_BOUNDS.items():
            for pv, valid in [(low-1,False),(low,True),(high,True),(high+1,False)]:
                with self.subTest(sensor=sensor,pv=pv):
                    h=ScanHarness()
                    s=h.scan(SENSORTYPE_CH1=sensor,PV_CH1=pv,ctlp_SV=high,
                             myAlarmH_value=high,myAlarmL_value=low,ctlp_runStop=0,AT_ok=1)
                    self.assertEqual(s["sensorInputValid_CH1"],valid)
                    self.assertEqual(s["ctlp_SV"],high)
                    if valid:
                        self.assertEqual(s["ctlp_PV"],pv)
                        self.assertTrue(s["sensorConfigValid_CH1"])
                        self.assertEqual(s["systemMode"],1)
                        self.assertEqual(s["sensorInputStatus_CH1"],0)
                        self.assert_no_control(h)
                        self.assert_off(s)
                    else:
                        self.assertEqual(s["sensorInputStatus_CH1"],4)
                        self.assertEqual((s["systemMode"],s["DO_PIN"]),(2,1))
                        self.assert_no_control(h)
                        self.assert_off(s)

    def test_plc_screenshot_j_type_recovers_without_run(self):
        h=ScanHarness()
        s=h.scan(SENSORTYPE_CH1=1,PV_CH1=253,ctlp_SV=1300,
                 myAlarmH_value=1750,myAlarmL_value=100,ctlp_runStop=0)
        self.assertEqual((s["mySensorPeakL_value"],s["mySensorPeakH_value"]),(-1000,12000))
        self.assertEqual((s["sensorLimitStatus_CH1"],s["sensorInputStatus_CH1"],
                          s["sensorConfigStatus_CH1"],s["ctlp_PV"],s["systemMode"]),(0,0,0,253,1))
        self.assertTrue(s["sensorInputValid_CH1"])
        self.assertTrue(s["sensorConfigValid_CH1"])
        self.assertEqual(s["DO_PIN"],0)
        self.assert_no_control(h)
        self.assert_off(s)

    def test_range_and_type_errors_do_not_clip_pv(self):
        for args,status in [({"SENSORTYPE_CH1":23},2),({"SENSORTYPE_CH1":65535},2),
                            ({"PV_CH1":13001},4),({"PV_CH1":-2001},4)]:
            h=ScanHarness()
            h.scan(ctlp_runStop=1,AT_ok=1)
            s=h.scan(**args)
            self.assertEqual((s["sensorInputStatus_CH1"],s["ctlp_PV"],s["systemMode"]),(status,250,2))
            self.assertFalse(h.called("FN_sensorLPF"))
            self.assert_no_control(h)
            self.assert_off(s)

    def test_bad_filtered_sample_is_not_published(self):
        h=ScanHarness()
        h.scan(ctlp_runStop=1,AT_ok=1)
        h.filter_override=15000
        s=h.scan(PV_CH1=300)
        self.assertTrue(h.called("FN_sensorLPF"))
        self.assertEqual((s["sensorInputStatus_CH1"],s["ctlp_PV"],s["systemMode"]),(5,250,2))
        self.assertFalse(s["sensorFilterReady_CH1"])
        self.assert_no_control(h)
        self.assert_off(s)

    def test_at_completion_still_transitions_to_pid(self):
        h=ScanHarness()
        h.at_finished=True
        s=h.scan(ctlp_runStop=1,AT_ok=0)
        self.assertTrue(h.called("myDELTA_DT_AT"))
        self.assertEqual((s["AT_ok"],s["ctlp_stage"]),(1,1))
        h.scan()
        self.assertTrue(h.called("myDELTA_DT_PID_FB"))

    def test_ctest_and_stop(self):
        h=ScanHarness()
        s=h.scan(ctlp_runStop=3)
        self.assertTrue(h.called("myCtest"))
        self.assertEqual(s["MV_CH1"],200)
        s=h.scan(ctlp_runStop=0)
        self.assert_no_control(h)
        self.assert_off(s)

    def test_alarm_latch_and_invalid_pv_priority(self):
        h=ScanHarness()
        h.alarm=1
        s=h.scan(ctlp_runStop=1,AT_ok=1)
        self.assertEqual((s["systemMode"],s["ctlp_MV_fan"]),(3,999))
        self.assert_off(s) # alarm triggers below recovery threshold: latch still holds
        h.alarm=0
        s=h.scan(PV_CH1=-32700,ctlp_runStop=1,re_At=1)
        self.assertEqual((s["systemMode"],s["ctlp_MV_fan"]),(3,999))
        self.assertFalse(h.called("myAlarm"))
        self.assert_no_control(h)
        self.assert_off(s)
        s=h.recover(PV_CH1=300,ctlp_runStop=1)
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["ctlp_MV_fan"]),(1,0,0))
        self.assert_no_control(h)
        self.assert_off(s)

    def test_latched_overtemp_does_not_release_on_active_alarm_or_raw_high(self):
        h=ScanHarness()
        h.alarm=1
        h.scan(ctlp_runStop=1,AT_ok=1)
        s=h.scan(PV_CH1=300)
        self.assertEqual(s["systemMode"],3)
        h.alarm=0
        s=h.scan(PV_CH1=400)
        self.assertEqual(s["systemMode"],3)
        self.assert_off(s)


if __name__ == "__main__":
    unittest.main(verbosity=2)
