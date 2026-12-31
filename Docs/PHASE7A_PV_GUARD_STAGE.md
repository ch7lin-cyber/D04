# D04 Phase 7A — PV plausibility and controller-stage ownership

Baseline: branch1 / 2da274366ae27f608c495fd88e95988ffcf03696.

## Motivation and actual PLC evidence (2026-12-31)

Corner RK3562, user-observed no-load test. Phase 6 baseline compiled and ran. User screenshots and confirmations showed K-type PV/SV/lookup, illegal Apply rejected, legal SV=350 Apply accepted, actual disconnect code -32766, Mode 2/DO mask 1/output 0, recovery to Mode 1/Stop/PV approximately 262; invalid MV ceiling 1001 produced Mode 4; Ctest MV 81 with ceiling 50 produced request and CH9 mirror 50; Stop output 0 but ctlp_stage remained 3; re-AT started at stage 2 with MV 50; manually selected PID PB/TI/TD 200/100/100 ran stage 3 with MV 50; FF 50 gave wide MV 100 but output ceiling 50; simulated Alarm High 200 latched Mode 3, fan request 999 with CH2 0; restoring High 1750 released Mode 3 and remained Stop.

During sensor fault, ctlp_PV was 12938 although previously approximately 261. An input surge before the device's error word is a hypothesis, not a recorded per-scan waveform. Physical polarity, electrical PWM duty, completed AT, closed-loop response, true thermal protection and scan timing are not established by screenshots.

## 1. L04 PV plausibility guard

New FB_PVPlausibility.CSV/ST. It is a generic engineering-value step checker, with L05-owned per-channel history via IN_OUT. No direct hardware access, Sensor Type codes, system modes, or PWM/DO decisions.

L05 APP_SensorProcessing connects it after raw snapshot, type support and range validation, before LPF. For DTDM04 temperature types 0..17, sensorPVStepLimit_CH1 defaults to 200 (20.0°C). The signed DINT difference from the last accepted raw PV is compared in both directions; exactly ±200 is accepted. Analog types 18..22 bypass the step check because actual engineering scaling is not yet established. Upstream invalid/error/range failure still applies to all types. The 3-scan recovery parameter applies to all types.

First valid observation at startup or a normal Type change seeds the baseline; a change during recovery does not clear recovery. Invalid raw/type/range, jump or bad filtered result clears filter readiness and initiates recovery. For temp, successive eligible recovery observations must differ by no more than the configured step limit, otherwise count restarts at 1. For analog, only input eligibility is checked; no delta limit. The rejected jump itself does not count. Input failure resets the count to zero. At 3 plausible observations the latest candidate is accepted, filter is seeded, and the recovery scan is blocked from control. Actual input is preserved in the raw snapshot; ctlp_PV holds last published valid result while invalid.

| sensorInputStatus_CH1 | Meaning |
|---:|---|
| 0 | Valid published PV |
| 1 | Raw device error |
| 2 | Unsupported sensor type |
| 4 | Raw outside range |
| 5 | Filtered outside range |
| 6 | Raw step exceeded (new) |
| 7 | Recovery pending (new) |
| 8 | Guard configuration invalid (new) |

Guard parameters are local L05 values, not global mapped register fields. Invalid guard configuration (temperature step limit <=0 or recovery scans <2) blocks input; existing raw error priority retained. Jump/invalid/pending input stops heating, turns on DO0 command and sets Mode 2 unless Mode 3 already latched. Any actual high PV accepted after confirmation is evaluated by Alarm; never restart automatically. There is no PV clipping or replacing raw error codes. This is not a guarantee against slow drift, several repeated high samples, stale PDO values, or a gradual climb below the per-observation limit. Three PLC scans can repeat one upstream sample; fresh-sample ACK/sequence would be needed for independent-sample confirmation. The guard is not an independent overtemperature safety circuit.

## 2. L05 stage owner and diagnostic cleanup

Retain ctlp_stage variable and every existing external PID/AT/Ctest pin binding. Select owner 0 Stop, 1 AT, 2 PID, 3 Ctest. Reset stage to 1 on entry to different owner (including Stop -> Run, Ctest -> AT/PID, AT -> PID, Run -> Ctest) and on final Stop/fault. Continue stage across scans of the same selected path. Accepted re_At command explicitly selects Run=1/AT from any currently permitted path, including Ctest, resets AT_ok=0, stage=1 and consumes command. Invalid or transition scans reject Run/re-AT through existing L05 stop behavior. AT completion still selects PID on next scan at stage 1.

FF MV starts at 0 every scan and is populated only by active PID path. Final post-event Stop clears FF and stage owner; controlMV1Wide is intentionally retained for the triggering scan as diagnostic evidence, reset next scan. Post-event non-normal mode clears controlScanPermit. PID/AT library must still honor its existing stage=1 initialization contract; real output response needs new PLC confirmation. No changes to external global addresses, L03 output mappings, PID/AT pin names or directions. No automatic restart added.

## 3. Host test and PLC retest plan

New monitor slots 64..75; original 0..63 unchanged. See DEBUG_VAR_MAP.md. Run `python Tools/run_phase6_checks.py --report` to generate PHASE7_HOST_TEST_REPORT.md. Existing 78 groups plus 10 Phase 7 groups = 88. Actual newly edited ST executed by host subset interpreter with external FB test doubles.

Import the new L04 FB and updated POU CSV/ST. Confirm the new local ARRAY [0..75] OF DINT declaration and IN_OUT bindings compile. With heating physically isolated and Stop:
1. Use isolated simulation or device-approved fault test (do not force debugVar): baseline PV 261, one eligible in-range PV 12938, followed by error -32766. For the jump scan expect Mode 2, input status 6, guard status 2, accepted PV held near 261, DO0=1, all PWM=0. If error takes priority, status 1. When healthy raw returns, two plausible scans remain blocked and third accepts/reseeds, then Stop remains. The one-scan jump may be invisible in an online periodically refreshed monitor; slots 72..74 retain last rejected jump PV, delta and count across recovery; use PLC trace to reconstruct timing. Automatic hardware disconnection waveform may not match this exact synthetic sequence.
2. Test ±200 accepted / ±201 rejected, recovery resets on new jump/error. In confirmed steady mode 1, explicitly select Run only for isolated no-load tests.
3. Cycle Ctest -> Stop -> PID or AT -> Stop: owner 3 -> 0 -> 2 or 1 -> 0, stage resets to 1 on Stop and at new owner entry. Re-AT from Ctest selects AT. Use the previous 50 limit and known bench parameters when appropriate. Do not mark AT completed for operational use based on bench tests.
4. Repeat FF add and Stop/Alarm fault/recovery; FF live value=0 after Stop; CH2 always 0, output 0 in fault, Mode 3 priority unchanged. Confirm real physical outputs separately.

## 4. Remaining decisions

Do not change the fixed 350 overtemperature release threshold in this phase: user still needs to define release behavior per Type (especially B-Type) and analog engineering units. Assess the real device's sample update/freshness mechanism and physical independent safety before attaching a heating load. Phase 7A is not yet PLC-compiled or hardware-verified.
