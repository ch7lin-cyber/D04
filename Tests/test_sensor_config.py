"""Phase 4: actual configuration validator ST and integrated L05 scans.

The host runner executes the exported CSV/ST with external FB test doubles;
it does not model device-side Sensor Type acknowledgment or physical I/O.
"""
import unittest

from test_sensor_chain import CONFIG, RANGE, ScanHarness, TYPE_BOUNDS, UNKNOWN_TYPES


class TestAnalogInputConfigService(unittest.TestCase):
    def test_query_does_not_map_requested_type(self):
        for sensor, status in [(code,0) for code in TYPE_BOUNDS] + [(code,1) for code in UNKNOWN_TYPES]:
            with self.subTest(sensor=sensor):
                s=RANGE.run({"sensorType":sensor,"currentSensorType":2,"applyEnable":False})
                self.assertEqual((s["sensorType_OUT"],s["Status"]),(2,status))

    def test_only_supported_authorized_types_are_mapped(self):
        for sensor, status in [(code,0) for code in TYPE_BOUNDS] + [(code,1) for code in UNKNOWN_TYPES]:
            with self.subTest(sensor=sensor):
                s=RANGE.run({"sensorType":sensor,"currentSensorType":2,"applyEnable":True})
                self.assertEqual((s["sensorType_OUT"],s["Status"]),(sensor if status==0 else 2,status))
                if status:
                    self.assertEqual((s["temperatureTopLimit"],s["temperatureBtmLimit"]),(0,0))


class TestSensorConfigurationValidator(unittest.TestCase):
    def check(self, overrides, status):
        data = {"rangeStatus": 0, "rangeLow": -2000, "rangeHigh": 13000,
                "SV_IN": 1300, "alarmH_IN": 1750, "alarmL_IN": 100}
        s = CONFIG.run({**data, **overrides})
        self.assertEqual((s["configValid"], s["Status"]), (status == 0, status))
        for key, value in {**data, **overrides}.items():
            self.assertEqual(s[key], value)  # no clipping or mutation

    def test_valid_ranges_and_exact_boundaries(self):
        for lo, hi in TYPE_BOUNDS.values():
            for sv in [lo, (lo+hi)//2, hi]:
                self.check({"rangeLow": lo, "rangeHigh": hi, "SV_IN": sv,
                            "alarmH_IN": hi, "alarmL_IN": lo}, 0)
                self.check({"rangeLow": lo, "rangeHigh": hi, "SV_IN": sv,
                            "alarmH_IN": sv, "alarmL_IN": sv}, 0)

    def test_invalid_values_and_priority(self):
        for values, status in [
            ({"rangeStatus":1,"rangeLow":2,"rangeHigh":1,"SV_IN":32767}, 1),
            ({"rangeLow":1,"rangeHigh":1}, 2),
            ({"rangeLow":2,"rangeHigh":1}, 2),
            ({"SV_IN":13001}, 3), ({"SV_IN":-2001}, 3),
            ({"alarmH_IN":13001}, 4), ({"alarmH_IN":-2001}, 4),
            ({"alarmL_IN":13001}, 5), ({"alarmL_IN":-2001}, 5),
            ({"alarmH_IN":99,"alarmL_IN":100}, 6),
            ({"SV_IN":13001,"alarmH_IN":13001,"alarmL_IN":-2001}, 3),
        ]:
            with self.subTest(values=values):
                self.check(values, status)


class TestSensorConfigurationChain(unittest.TestCase):
    def assert_heat_off(self, s):
        self.assertEqual((s["MV_CH1"],s["MV_CH2"],s["MV_CH9"]), (0,0,0))

    def assert_no_control(self,h):
        for name in ["myDELTA_DT_PID_FB","myDELTA_DT_AT","myCtest","FN_FFcontrol_Linear"]:
            self.assertFalse(h.called(name),name)

    def apply(self,h,*,sensor=0,sv=500,hi=1750,lo=100,**overrides):
        return h.scan(sensorConfigApply_CH1=True,sensorConfigReqType_CH1=sensor,
                      sensorConfigReqSV_CH1=sv,sensorConfigReqAlarmH_CH1=hi,
                      sensorConfigReqAlarmL_CH1=lo,**overrides)

    def configuration(self,s):
        return tuple(s[k] for k in ["SENSORTYPE_CH1","ctlp_SV","myAlarmH_value","myAlarmL_value"])

    def test_startup_and_staging_without_apply(self):
        h=ScanHarness()
        s=h.scan()
        self.assertTrue(s["sensorConfigValid_CH1"])
        self.assertEqual(s["sensorConfigApplyStatus_CH1"],65535)
        self.assertFalse(s["sensorConfigApplyDone_CH1"])
        before=self.configuration(s)
        s=h.scan(sensorConfigReqType_CH1=2,sensorConfigReqSV_CH1=4000,
                 sensorConfigReqAlarmH_CH1=4000,sensorConfigReqAlarmL_CH1=-2000)
        self.assertEqual(self.configuration(s),before)
        self.assertFalse(s["sensorConfigApplyDone_CH1"])

    def test_valid_apply_all_supported_codes_uses_manual_bounds(self):
        for code,(lo,hi) in TYPE_BOUNDS.items():
            with self.subTest(code=code):
                h=ScanHarness()
                mid=(lo+hi)//2
                s=self.apply(h,sensor=code,sv=mid,hi=hi,lo=lo,
                             PV_CH1=mid,ctlp_runStop=0)
                self.assertEqual(self.configuration(s),(code,mid,hi,lo))
                self.assertEqual((s["sensorConfigApplyStatus_CH1"],s["sensorConfigMapStatus_CH1"]),(0,0))
                self.assertTrue(s["sensorConfigValid_CH1"])
                self.assertTrue(s["sensorInputValid_CH1"])
                self.assertEqual((s["sensorConfigReqRangeLow_CH1"],s["sensorConfigReqRangeHigh_CH1"]),(lo,hi))
                self.assert_no_control(h)
                self.assert_heat_off(s)

    def test_successful_apply_same_type_is_atomic_and_consumed(self):
        h=ScanHarness()
        h.scan(ctlp_runStop=1,AT_ok=1)
        s=self.apply(h,sv=800,hi=1800,lo=150)
        self.assertEqual(self.configuration(s),(0,800,1800,150))
        self.assertEqual((s["sensorConfigApplyDone_CH1"],s["sensorConfigApply_CH1"],
                          s["sensorConfigApplyStatus_CH1"],s["sensorConfigReqValid_CH1"]),
                         (True,False,0,True))
        self.assertTrue(h.called("myDELTA_DT_PID_FB"))
        # The exact, newly applied SV reaches PID and Alarm in the same scan.
        calls=dict(h.calls)
        self.assertEqual(calls["myDELTA_DT_PID_FB"]["SV"],800)
        self.assertEqual(calls["myAlarm"]["alarmH_value"],1800)
        s=h.scan(sensorConfigReqSV_CH1=900)
        self.assertEqual(s["ctlp_SV"],800)
        self.assertEqual(s["sensorConfigApplyStatus_CH1"],0)
        self.assertFalse(s["sensorConfigApplyDone_CH1"])

    def test_invalid_apply_changes_nothing_even_when_running(self):
        vectors=[({"sensor":23},1),({"sensor":2,"sv":4001},3),
                 ({"sensor":2,"hi":4001},4),({"sensor":2,"lo":-2001},5),
                 ({"sensor":2,"hi":100,"lo":200},6)]
        for values,status in vectors:
            with self.subTest(values=values):
                h=ScanHarness()
                s=h.scan(ctlp_runStop=1,AT_ok=1)
                before=self.configuration(s)
                s=self.apply(h,**values)
                self.assertEqual(self.configuration(s),before)
                self.assertEqual((s["sensorConfigApplyStatus_CH1"],s["sensorConfigApplyDone_CH1"],
                                  s["sensorConfigApply_CH1"],s["sensorConfigReqValid_CH1"]),
                                 (status,True,False,False))
                self.assertTrue(s["sensorConfigValid_CH1"])
                self.assertTrue(h.called("myDELTA_DT_PID_FB"))
                self.assertEqual((s["systemMode"],s["MV_CH1"],s["DO_PIN"]),(1,500,0))
                s=h.scan()
                self.assertEqual(s["sensorConfigApplyStatus_CH1"],status)
                self.assertFalse(s["sensorConfigApplyDone_CH1"])

    def test_valid_type_apply_requires_manual_run_and_retune(self):
        for startup in [True,False]:
            with self.subTest(startup=startup):
                h=ScanHarness()
                if not startup:
                    h.scan(ctlp_runStop=1,AT_ok=1)
                s=self.apply(h,sensor=2,sv=3000,hi=4000,lo=-2000,PV_CH1=250,ctlp_runStop=1,AT_ok=1)
                self.assertEqual(self.configuration(s),(2,3000,4000,-2000))
                self.assertEqual(s["sensorType_CH1_snapshot"],2)
                self.assertTrue(s["sensorConfigAppliedTypeChanged_CH1"])
                self.assertTrue(s["sensorConfigChanged_CH1"])
                self.assertEqual((s["ctlp_stage"],s["ctlp_runStop"],s["AT_ok"]),(1,0,0))
                self.assert_no_control(h)
                self.assert_heat_off(s)
                s=h.scan()
                self.assert_no_control(h)
                self.assertFalse(s["sensorConfigAppliedTypeChanged_CH1"])
                s=h.scan(ctlp_runStop=1)
                self.assertTrue(h.called("myDELTA_DT_AT"))

    def test_external_type_change_invalidates_config_without_clipping(self):
        h=ScanHarness()
        h.scan(ctlp_SV=10000,myAlarmH_value=12000,ctlp_runStop=1,AT_ok=1)
        s=h.scan(SENSORTYPE_CH1=2)
        self.assertEqual(self.configuration(s),(2,10000,12000,100))
        self.assertTrue(s["sensorInputValid_CH1"])
        self.assertFalse(s["sensorConfigValid_CH1"])
        self.assertEqual((s["systemMode"],s["sensorConfigStatus_CH1"],s["DO_PIN"],s["doDecisionReason"]),(4,3,1,8))
        self.assertFalse(h.called("myAlarm"))
        self.assert_no_control(h)
        self.assert_heat_off(s)
        s=self.apply(h,sensor=2,sv=2500,hi=3500,lo=100,ctlp_runStop=1)
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["sensorConfigStatus_CH1"],s["DO_PIN"]),(1,0,0,0))
        self.assert_no_control(h)
        self.assert_heat_off(s)

    def test_direct_invalid_config_stops_all_paths_and_requires_restart(self):
        for run,at in [(1,1),(1,0),(3,1)]:
            for field,bad,status in [("ctlp_SV",13001,3),("myAlarmH_value",13001,4),
                                     ("myAlarmL_value",-2001,5),("myAlarmH_value",99,6)]:
                with self.subTest(run=run,at=at,field=field):
                    h=ScanHarness()
                    h.scan(ctlp_runStop=run,AT_ok=at)
                    s=h.scan(**{field:bad},re_At=1)
                    self.assertEqual(s[field],bad)
                    self.assertEqual((s["systemMode"],s["sensorConfigStatus_CH1"],s["DO_PIN"],s["doDecisionReason"]),(4,status,1,8))
                    self.assertFalse(s["controlScanPermit"])
                    self.assertFalse(h.called("myAlarm"))
                    self.assertFalse(h.called("myLogic"))
                    self.assert_no_control(h)
                    self.assert_heat_off(s)
                    s=self.apply(h,ctlp_runStop=run)
                    self.assertEqual((s["systemMode"],s["ctlp_runStop"]),(1,0))
                    self.assert_no_control(h)
                    self.assert_heat_off(s)

    def test_valid_apply_on_sensor_fault_does_not_override_sensor_state(self):
        h=ScanHarness()
        s=self.apply(h,sensor=2,sv=3000,hi=4000,lo=100,PV_CH1=-32768,ctlp_runStop=1)
        self.assertEqual(self.configuration(s),(2,3000,4000,100))
        self.assertTrue(s["sensorConfigValid_CH1"])
        self.assertFalse(s["sensorInputValid_CH1"])
        self.assertEqual((s["systemMode"],s["DO_PIN"],s["doDecisionReason"]),(2,1,2))
        self.assert_no_control(h)
        self.assert_heat_off(s)

    def test_overtemp_latch_not_released_by_invalid_config_or_apply(self):
        h=ScanHarness()
        h.alarm=1
        s=h.scan(PV_CH1=400,ctlp_runStop=1,AT_ok=1)
        self.assertEqual(s["systemMode"],3)
        h.alarm=0
        s=h.scan(PV_CH1=300,myAlarmH_value=13001)
        self.assertEqual((s["systemMode"],s["DO_PIN"],s["doDecisionReason"]),(3,1,3))
        self.assertFalse(h.called("myAlarm"))
        self.assert_heat_off(s)
        # Repairing config is not enough while raw temperature remains high.
        s=self.apply(h,PV_CH1=400)
        self.assertEqual((s["systemMode"],s["DO_PIN"]),(3,1))
        s=h.scan(PV_CH1=300)
        self.assertEqual((s["systemMode"],s["ctlp_runStop"],s["DO_PIN"]),(1,0,0))
        self.assert_heat_off(s)


if __name__ == "__main__":
    unittest.main(verbosity=2)
