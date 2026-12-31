"""Verify the real L05 scan dispatch order and mapped outputs.

All calls (including local L03/L04 programs and external test doubles) are
traced. Tests use the exported ST/CSV, not a separate task implementation.
"""
import re
import unittest
from pathlib import Path
from test_sensor_chain import ScanHarness

ROOT = Path(__file__).resolve().parents[1]
START = ["myAnalogInput_CH1", "mySensorTypeCheck", "myAnalogInputConfigActive_CH1", "myControlConfigActive_CH1", "myPVPlausibility_CH1"]
APPLY = ["myAnalogInputConfigReq_CH1", "myControlConfigReq_CH1", "myAnalogInputConfigApply_CH1"]
PRE = ["FN_ValidateMVLimits","FN_ValidateMVLimits"]
END = ["myDO_Output", "FN_outPWM_K", "myPWM_Output_CH1",
       "FN_outPWM_K", "myPWM_Output_CH2", "myPWM_Output_CH9"]


class TraceBlock:
    def __init__(self, name, target, log):
        self.name, self.target, self.log = name, target, log
        self.inputs, self.outputs, self.inouts = target.inputs, target.outputs, target.inouts

    def run(self, args):
        result = self.target.run(args)
        self.log.append((self.name, dict(args), dict(result)))
        return result


class TraceScan(ScanHarness):
    def __init__(self):
        super().__init__()
        self.trace = []
        self.blocks = {name: TraceBlock(name, target, self.trace)
                       for name, target in self.blocks.items()}

    def scan(self, **overrides):
        self.trace.clear()
        return super().scan(**overrides)

    def names(self):
        return [entry[0] for entry in self.trace]


class TestTaskSequence(unittest.TestCase):
    def test_phase_sections_in_order_and_single_output_writers(self):
        text = (ROOT / "POU_QS5_1.txt").read_text(encoding="utf-8")
        names = re.findall(r"^// \[L05-(\d\d)\] (APP_\w+)$", text, re.M)
        self.assertEqual(names, [(f"{i:02}", name) for i, name in enumerate([
            "APP_SensorConfiguration", "APP_SensorProcessing",
            "APP_TaskDelegate_PreControl", "APP_ControlLoop", "APP_AlarmLogic",
            "APP_SystemEvent", "APP_DO_Output", "APP_PWM_Output"])])
        code = re.sub(r"//[^\n]*", "", text)
        for pin, svc_pin in [("DO_PIN", "DO_OUT"), ("MV_CH1", "PWM_OUT"),
                             ("MV_CH2", "PWM_OUT"), ("MV_CH9", "PWM_OUT"),
                             ("SENSORTYPE_CH1","sensorType_OUT")]:
            self.assertEqual(len(re.findall(rf"\b{svc_pin}\s*=>\s*{pin}\b", code)), 1)
            self.assertNotRegex(code, rf"\b{pin}\s*:=")

    def test_at_then_pid_feedforward_scan_order(self):
        h = TraceScan()
        h.at_finished = True
        h.scan(ctlp_runStop=1, AT_ok=0)
        self.assertEqual(h.names(), START + PRE + ["myDELTA_DT_AT", "FN_ControlMV_Normalize", "myAlarm", "myLogic"] + END)
        s = h.scan()
        self.assertEqual(h.names(), START + ["FN_sensorLPF"] + PRE + ["myDELTA_DT_PID_FB",
                                             "FN_FFcontrol_Linear", "FN_ControlMV_Normalize", "myAlarm", "myLogic"] + END)
        self.assertEqual((s["MV_CH1"], s["MV_CH9"], s["MV_CH2"]), (500,500,0))

    def test_apply_precedes_snapshot_and_blocks_changed_type(self):
        h = TraceScan()
        h.scan(ctlp_runStop=1, AT_ok=1)
        s = h.scan(sensorConfigApply_CH1=True, sensorConfigReqType_CH1=2,
                   sensorConfigReqSV_CH1=3000, sensorConfigReqAlarmH_CH1=3500,
                   sensorConfigReqAlarmL_CH1=100)
        self.assertEqual(h.names(), APPLY + START + PRE + ["FN_ControlMV_Normalize","myAlarm","myLogic"] + END)
        self.assertEqual((s["sensorType_CH1_snapshot"],s["ctlp_runStop"],s["MV_CH1"]),(2,0,0))
        self.assertEqual(h.trace[3][1]["sensorType_IN"],2)

    def test_queries_read_only_and_rejected_request_never_maps(self):
        h = TraceScan()
        h.scan(ctlp_runStop=0)
        s = h.scan(sensorConfigApply_CH1=True, sensorConfigReqType_CH1=2,
                   sensorConfigReqSV_CH1=4001)
        self.assertEqual(s["sensorConfigApplyStatus_CH1"],3)
        self.assertEqual(s["SENSORTYPE_CH1"],0)
        self.assertNotIn("myAnalogInputConfigApply_CH1",h.names())
        for name,args,result in h.trace:
            if name in ("myAnalogInputConfigReq_CH1","myAnalogInputConfigActive_CH1"):
                self.assertFalse(args["applyEnable"])
                self.assertEqual(result["sensorType_OUT"],args["currentSensorType"])

    def test_authorized_mapping_occurs_between_validation_and_snapshot(self):
        h = TraceScan()
        s = h.scan(sensorConfigApply_CH1=True,sensorConfigReqType_CH1=2,
                   sensorConfigReqSV_CH1=4000,sensorConfigReqAlarmH_CH1=4000,
                   sensorConfigReqAlarmL_CH1=100)
        self.assertEqual(h.names()[:4],APPLY+["myAnalogInput_CH1"])
        _,args,result=h.trace[2]
        self.assertTrue(args["applyEnable"])
        self.assertEqual(result["sensorType_OUT"],2)
        self.assertEqual(s["sensorConfigMapStatus_CH1"],0)
        self.assertEqual((s["SENSORTYPE_CH1"],s["sensorType_CH1_snapshot"],s["ctlp_SV"]),(2,2,4000))

    def test_ctest_and_stop_still_evaluate_alarm(self):
        h = TraceScan()
        h.scan(ctlp_runStop=3)
        self.assertEqual(h.names(), START + PRE + ["myCtest","FN_ControlMV_Normalize","myAlarm","myLogic"] + END)
        h.scan(ctlp_runStop=0)
        self.assertEqual(h.names(), START + ["FN_sensorLPF"] + PRE + ["FN_ControlMV_Normalize","myAlarm","myLogic"] + END)

    def test_fault_paths_still_map_all_outputs_each_scan(self):
        for fault in [{"PV_CH1":-32768},{"ctlp_SV":13001}]:
            with self.subTest(fault=fault):
                h = TraceScan()
                h.scan(ctlp_runStop=1,AT_ok=1)
                s = h.scan(**fault)
                middle = [] if "PV_CH1" in fault else ["FN_sensorLPF"]
                self.assertEqual(h.names(), START + middle + PRE + ["FN_ControlMV_Normalize"] + END)
                self.assertEqual((s["DO_PIN"],s["MV_CH1"],s["MV_CH2"],s["MV_CH9"]),(1,0,0,0))
                self.assertFalse(h.trace[-4][1]["outputEnable"])
                self.assertFalse(h.trace[-1][1]["outputEnable"])

    def test_post_control_alarm_protection_before_mapping(self):
        h = TraceScan()
        h.alarm = 1
        s = h.scan(ctlp_runStop=1,AT_ok=1)
        self.assertEqual(h.names(), START + PRE + ["myDELTA_DT_PID_FB","FN_FFcontrol_Linear",
                                             "FN_ControlMV_Normalize","myAlarm","myLogic"] + END)
        self.assertEqual((s["systemMode"],s["DO_PIN"],s["MV_CH1"],s["MV_CH2"],s["MV_CH9"]),
                         (3,1,0,0,0))
        self.assertEqual(h.trace[-6][1]["DO_IN"],1)
        self.assertEqual(h.trace[-5][1]["MV_IN"],0)
        self.assertFalse(h.trace[-4][1]["outputEnable"])
        self.assertFalse(h.trace[-2][1]["outputEnable"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
