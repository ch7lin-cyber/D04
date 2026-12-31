# D04 Phase 7B — Frozen PV reference + timed recovery

Baseline: branch1 Phase 7A, 7e804b62fedd1df3aaf58393314221be2238ae94.

## Evidence and timing

User bench video IMG_5258.mp4 (2026-12-31): initial accepted PV 265; during unplugging, the online monitor showed accepted raw PV 6190 and then 12926. At the end the guard showed upstream invalid (1), recovering (1), count 0, last jump raw 9936, last jump delta 261, rejected observations 5. The video did not establish the complete post-reconnect sequence or scan-level waveform. This proves the Phase 7A candidate-to-candidate recovery could accept a sustained false high before the device error code.

User confirmed POU period 10 ms and PV_CH1/PDO update period 20 ms. The source has no sampling sequence, Data Ready or update timestamp: PDO output is directly written and PV directly read. No mapped input/output fields are added.

## Frozen reference recovery

- L04 generic FB_PVPlausibility retains last accepted PV during any invalid interval. While recovering, a temperature candidate must be within inclusive ±200 raw (20.0°C) of the frozen reference AND adjacent eligible candidates must be within ±200. A candidate outside the reference sets guard status 2 and resets count to 0, regardless of how long the high value persists. An adjacent discontinuity inside the fixed band starts a new window at count 1.
- L05 local sensorPVRecoveryScans_CH1 defaults to **7** and rejects settings below 7 (status 4). At t=0 first valid eligible observation counts 1; at t=60 ms seventh observation counts 7. 7 observations are 6 nominal 10 ms intervals, covering 3 nominal 20 ms PDO periods. This is a scan-based time proxy, NOT independent samples, a wall-clock timer, transport freshness or a guarantee of three distinct ADC conversions. If the POU period is changed, re-evaluate the setting. An input error, reference excursion or invalid configuration interrupts the window; heating is inhibited immediately, without waiting for the confirmation period.
- Existing analog types 18..22 keep step checks disabled (units unverified); the validity/window rules still apply. A type change while recovering cannot discard an incompatible old reference; guard status 5/input status 9 block recovery, even if a different type disables step checks. Returning to the original type permits recovery against the original reference. A healthy valid Type change retains existing initialization/retune behavior.
- If no valid reference has ever existed (startup disconnected), the first eligible candidate seeds a provisional fixed anchor for the seven-observation window; no accepted PV is published until confirmation. A genuinely high stable initial value or stale PDO may still pass when no prior reference exists.
- LPF out-of-range rolls back the accepted raw reference; held ctlp_PV is unchanged. Recovery completion reseeds LPF and Mode 1 remains Stop. No PID/AT/Ctest pin, global word, L03 service or output mapping changes. Mode 3 retains existing priority and release rules.
- Status 2 may persist on every rejected scan; debugVar[74] counts rejected observations, not independent samples. [65] is delta from comparable accepted raw, zero if unavailable; [73] captures this delta when status 2 occurs.

## Explicit rebase after a real change >20°C

The frozen reference prevents automatic recovery when actual temperature changed more than 20°C during a fault. A local one-shot BOOL `sensorPVRebaseRequest_CH1` is provided for controlled bench/service use only after independently confirming the actual input is healthy. Do not force debugVar. Request requires sensor fault Mode 2, RunStop=0, re_At=0, mapped MV_CH1/MV_CH2/MV_CH9 commands zero, guard recovering, no type switch in same scan, valid raw/range and SV/Alarm config, valid guard timing, and no pending confirmation. No request in Mode 3. The command consumes itself and fixes the current raw candidate as proposed reference without publishing it. It must pass the same full window. Invalid data, range/anchor excursion, type change, invalid active configuration, or loss of fault Mode 2 cancels the manual attempt. Successful acceptance still requires a separate Run; existing Alarm/Logic operates on the confirmed PV. Status 65535 idle, 0 granted, 1 rejected, 2 completed, 3 aborted. Never use this as an automatic fault clear or as a substitute for independent measurement/overtemperature protection.

## PLC files and test procedure

Import FB_/FB_PVPlausibility.CSV and .txt, then POU_QS5_1.CSV and .txt. Local debugVar array expands to 0..80; existing 0..75 unchanged. New [76] reference known, [77] pending manual confirmation, [78] request status, [79] accepted type, [80] proposed anchor. See DEBUG_VAR_MAP.md.

Keep heater energy physically isolated and PLC in Stop:
1. Normal K-type PV ~265, [64]=0 [71]~265 [74]=0 if freshly initialized, [69]=7.
2. Repeat actual approved unplug/reconnect test; during abnormal high raw or error, expect [71] and ctlp_PV held at pre-fault good PV, [64]=2 (out-of-band) or 1 (raw/range/type invalid), [66]=0, [67]=1, Mode 2 unless Mode 3 latched, MV_CH1=0/MV_CH9=0, DO0 command=1. [72..74] preserve rejected observations. Validate with PLC trace if available; online table is slower than POU.
3. Reconnect at similar stable temperature: first six eligible observations are blocked, seventh qualifies, Mode 1/Stop remains, [64]=0 [66]=7 [67]=0 [71]~265. Do not send a Run during this fault/reconnection test. Wait for fresh stable trace and verify output hardware independently.
4. With isolated bench simulation, stable raw outside frozen ±200 stays blocked indefinitely (even if repeated). Alternate sensor type while recovering is held until same type restored or explicit manual confirmation.
5. For real temperature outside the band, independently verify healthy data before one-shot service confirmation. Test the reject/abort cases and no automatic Run with heater isolated; do not use manual rebase in ordinary sensor reconnect test.

Limitations: no producer freshness metadata, no independent hardware protection or timing proof from this software. Slow drift below the ordinary adjacent-step limit before any detected fault may still move the accepted reference. No DUT device safety claim is made. Host tests use actual exported ST interpreted with external FB test doubles, not Corner PLC compiler/runtime or real I/O.
