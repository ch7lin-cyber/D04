"""Validate the actual SVC_DO_Output ST and the complete L05 scan.
External blocks are mocked by ScanHarness; no physical DO polarity is modeled.
"""
import unittest
from test_sensor_chain import DO, ScanHarness


class TestDOService(unittest.TestCase):
    def test_every_4_bit_mask_and_disabled(self):
        for mask in range(16):
            for enable in (True, False):
                with self.subTest(mask=mask, enable=enable):
                    s = DO.run({"DO_IN": mask, "outputEnable": enable})
                    self.assertEqual((s["DO_OUT"], s["Status"]),
                                     (mask, 0) if enable else (0, 1))

    def test_invalid_mask_and_disabled_priority(self):
        for mask in [-32768, -1, 16, 255, 32767]:
            for enable in (True, False):
                s = DO.run({"DO_IN": mask, "outputEnable": enable})
                self.assertEqual((s["DO_OUT"], s["Status"]), (0, 2 if enable else 1))


class TestDOChain(unittest.TestCase):
    def check(self, s, *, mask, reason, enabled=True, status=0):
        self.assertEqual((s["DO_PIN"], s["doDecisionReason"], s["doOutputEnable"], s["doOutputStatus"]),
                         (mask, reason, enabled, status))

    def assert_heat_off(self, s):
        self.assertEqual((s["MV_CH1"], s["MV_CH9"], s["MV_CH2"]), (0, 0, 0))

    def test_default_logic_and_select_direct_alarm(self):
        h = ScanHarness()
        h.alarm = 1
        h.logic_override = 10
        # Independent of heater Run: a stopped controller may still report an Alarm.
        s = h.scan(ctlp_runStop=0)
        self.check(s, mask=10, reason=0)
        self.assert_heat_off(s)
        s = h.scan(doSourceSelect=1)
        self.check(s, mask=1, reason=1)
        self.assertEqual(s["mylogic1_result"], 10)
        h.alarm = 0
        self.check(h.scan(), mask=0, reason=1)
        self.check(h.scan(doSourceSelect=0), mask=10, reason=0)

    def test_full_logic_mask_range_without_signed_conversion(self):
        h = ScanHarness()
        for mask in range(16):
            h.logic_override = mask
            self.check(h.scan(doSourceSelect=0), mask=mask, reason=0)

    def test_invalid_logic_never_wraps_or_masks(self):
        h = ScanHarness()
        h.logic_override = 7
        self.check(h.scan(), mask=7, reason=0)
        for mask in [16, 255, 32768, 65535]:
            h.logic_override = mask
            s = h.scan(DO_PIN=15)
            self.check(s, mask=0, reason=6, enabled=False, status=1)
            self.assertFalse(s["logicResultValid"])
            self.assertEqual(s["mylogic1_result"], mask)
        # Direct Alarm source can be used even with an invalid unselected Logic result.
        h.alarm = 1
        self.check(h.scan(doSourceSelect=1), mask=1, reason=1)
        h.logic_override = 3
        self.check(h.scan(doSourceSelect=0), mask=3, reason=0)

    def test_invalid_alarm_stops_heat_and_skips_logic(self):
        for value in [-32768, -1, 2, 32767]:
            with self.subTest(alarm=value):
                h = ScanHarness()
                h.scan(ctlp_runStop=1, AT_ok=1)
                h.alarm = value
                s = h.scan(doSourceSelect=0)
                self.check(s, mask=0, reason=5, enabled=False, status=1)
                self.assertEqual(s["ctlp_DO"], value)
                self.assertFalse(h.called("myLogic"))
                self.assertFalse(s["alarmResultValid"])
                self.assertFalse(s["logicResultValid"])
                self.assertFalse(s["controlScanPermit"])
                self.assertEqual((s["ctlp_runStop"], s["ctlp_stage"], s["ctlp_MV1"], s["ctlp_MV2"]), (0,1,0,0))
                self.assert_heat_off(s)
                self.check(h.scan(doSourceSelect=1), mask=0, reason=5, enabled=False, status=1)
                h.alarm = 0
                s = h.scan()
                self.assert_heat_off(s)
                self.assertFalse(h.called("myDELTA_DT_PID_FB"))

    def test_invalid_selector_and_unknown_system_mode(self):
        h = ScanHarness()
        h.logic_override = 3
        self.check(h.scan(), mask=3, reason=0)
        for source in [2, 65535]:
            self.check(h.scan(doSourceSelect=source), mask=0, reason=4, enabled=False, status=1)
        s = h.scan(systemMode=99, doSourceSelect=0)
        self.check(s, mask=0, reason=7, enabled=False, status=1)
        self.assert_heat_off(s)

    def test_sensor_fault_overrides_stale_logic_and_recovers(self):
        for pv, sensor in [(-32768, 0), (250, 99), (13001, 0)]:
            with self.subTest(pv=pv, sensor=sensor):
                h = ScanHarness()
                h.logic_override = 9
                self.check(h.scan(), mask=9, reason=0)
                s = h.scan(PV_CH1=pv, SENSORTYPE_CH1=sensor)
                self.check(s, mask=s["doSensorFaultMask"], reason=2)
                self.assertFalse(h.called("myLogic"))
                self.assertFalse(s["logicResultValid"])
                self.assertEqual(s["mylogic1_result"], 9)  # diagnostic, no longer command
                self.assert_heat_off(s)
                h.logic_override = 5
                s = h.recover(PV_CH1=250, SENSORTYPE_CH1=0)
                self.check(s, mask=5, reason=0)
                self.assertTrue(s["logicResultValid"])
                self.assert_heat_off(s)

    def test_do0_indicator_default_policy(self):
        h = ScanHarness()
        self.check(h.scan(ctlp_runStop=1, AT_ok=1), mask=0, reason=0)
        s = h.scan(PV_CH1=-32768)
        self.assertEqual(s["doSensorFaultMask"], 1)
        self.assertIs(s["doProtectionOverrideEnable"], True)
        self.assertEqual(s["doProtectionMask"], 1)
        self.check(s, mask=1, reason=2)
        self.assert_heat_off(s)
        self.check(h.recover(PV_CH1=400), mask=0, reason=0)
        h.alarm = 1
        s = h.scan(ctlp_runStop=1)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=1, reason=3)
        self.assert_heat_off(s)
        h.alarm = 0
        s = h.scan(PV_CH1=400)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=1, reason=3)
        s = h.scan(PV_CH1=-32768)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=1, reason=3)
        s = h.recover(PV_CH1=300)
        self.assertEqual(s["systemMode"], 1)
        self.check(s, mask=0, reason=0)
        self.assert_heat_off(s)

    def test_sensor_fault_mask_checked_by_service(self):
        h = ScanHarness()
        for mask in [0, 1, 15, -1, 16, 32767]:
            s = h.scan(PV_CH1=-32768, doSensorFaultMask=mask)
            self.check(s, mask=mask if 0 <= mask <= 15 else 0, reason=2,
                       status=0 if 0 <= mask <= 15 else 2)
            self.assertEqual(s["doRequest"], mask)
            self.assert_heat_off(s)

    def test_protection_default_and_current_result_when_no_override(self):
        h = ScanHarness()
        h.alarm = 1
        h.logic_override = 3
        s = h.scan(PV_CH1=400, ctlp_runStop=1, AT_ok=1, doProtectionOverrideEnable=False)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=3, reason=0)
        self.assert_heat_off(s)
        h.alarm = 0
        h.logic_override = 0
        s = h.scan(PV_CH1=400)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=0, reason=0)
        s = h.scan(PV_CH1=-32768)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=s["doSensorFaultMask"], reason=2)

    def test_protection_override_priority_and_release(self):
        h = ScanHarness()
        h.alarm = 1
        s = h.scan(PV_CH1=400, ctlp_runStop=1, AT_ok=1,
                   doProtectionOverrideEnable=True, doProtectionMask=4, doSensorFaultMask=2)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=4, reason=3)
        self.assert_heat_off(s)
        # Protection is latched, even after the Alarm clears or input becomes invalid.
        h.alarm = 0
        s = h.scan(PV_CH1=400)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=4, reason=3)
        s = h.scan(PV_CH1=-32768)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=4, reason=3)
        self.assert_heat_off(s)
        s = h.recover(PV_CH1=300)
        self.assertEqual(s["systemMode"], 1)
        self.check(s, mask=0, reason=0)
        self.assert_heat_off(s)

    def test_invalid_protection_mask_does_not_bypass_service(self):
        h = ScanHarness()
        h.alarm = 1
        s = h.scan(PV_CH1=400, ctlp_runStop=1, AT_ok=1,
                   doProtectionOverrideEnable=True, doProtectionMask=16, doSensorFaultMask=2)
        self.assertEqual(s["systemMode"], 3)
        self.check(s, mask=0, reason=3, status=2)
        self.assert_heat_off(s)
        s = h.scan(doProtectionMask=1)
        self.check(s, mask=1, reason=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
