# L05 debugVar monitor map

在 POU_QS5_1 宣告本地 VAR：`debugVar : ARRAY [0..63] OF DINT;`。每次 scan 最後（CH9 PWM mapping 完成後）更新全部 64 格；不接外部位址，不讀回控制程式，也不變更原控制接線。

PLC Monitor 只需新增 `debugVar` 後展開。使用 DINT 以原值保存 INT / UINT / DINT，BOOL 為 0 或 1；避免 UINT 65535 被解讀為 -1 或 wide MV 被截斷。溫度值使用原始 0.1°C，類比型別為顯示整數，MV 為 0.1%。不額外縮放。

這是**掃描結尾的結果**：當保護邏輯強制 Stop、PWM 被關閉時陣列呈現最終值，而非掃描前的命令值。ApplyDone 等一掃描脈衝可能因線上監看刷新率而錯過；請搭配持續保留的 ApplyStatus。不要強制 debugVar 來控制設備；要修改仍使用原始命令變數。

## Basic / sensor (0..19)

| Index | Variable | Source type |
|---:|---|---|
| 0 | `ctlp_runStop` | INT |
| 1 | `systemMode` | UINT |
| 2 | `controlScanPermit` | BOOL |
| 3 | `SENSORTYPE_CH1` | UINT |
| 4 | `PV_CH1` | INT |
| 5 | `sensorRawPV_CH1` | INT |
| 6 | `ctlp_PV` | INT |
| 7 | `ctlp_SV` | INT |
| 8 | `MV_CH1` | INT |
| 9 | `DO_PIN` | INT |
| 10 | `mySensorPeakL_value` | INT |
| 11 | `mySensorPeakH_value` | INT |
| 12 | `sensorRawStatus_CH1` | UINT |
| 13 | `sensorLimitStatus_CH1` | UINT |
| 14 | `sensorInputStatus_CH1` | UINT |
| 15 | `sensorInputValid_CH1` | BOOL |
| 16 | `sensorConfigStatus_CH1` | UINT |
| 17 | `sensorConfigValid_CH1` | BOOL |
| 18 | `sensorFilterReady_CH1` | BOOL |
| 19 | `sensorTransitionBlock_CH1` | BOOL |

## Sensor configuration (20..31)

| Index | Variable | Source type |
|---:|---|---|
| 20 | `sensorConfigReqType_CH1` | UINT |
| 21 | `sensorConfigReqSV_CH1` | INT |
| 22 | `sensorConfigReqAlarmH_CH1` | INT |
| 23 | `sensorConfigReqAlarmL_CH1` | INT |
| 24 | `sensorConfigApplyDone_CH1` | BOOL |
| 25 | `sensorConfigApplyStatus_CH1` | UINT |
| 26 | `sensorConfigReqValid_CH1` | BOOL |
| 27 | `sensorConfigMapStatus_CH1` | UINT |
| 28 | `sensorConfigReqRangeLow_CH1` | INT |
| 29 | `sensorConfigReqRangeHigh_CH1` | INT |
| 30 | `myAlarmH_value` | INT |
| 31 | `myAlarmL_value` | INT |

## Control / MV (32..47)

| Index | Variable | Source type |
|---:|---|---|
| 32 | `ctlp_stage` | INT |
| 33 | `AT_ok` | INT |
| 34 | `re_At` | INT |
| 35 | `ctlp_PIDh_PB` | INT |
| 36 | `ctlp_PIDh_TI` | INT |
| 37 | `ctlp_PIDh_TD` | INT |
| 38 | `ctlp_FF_MV` | INT |
| 39 | `controlMV1Wide` | DINT |
| 40 | `ctlp_MV1` | INT |
| 41 | `ctlp_MV2` | INT |
| 42 | `controlMVStatus` | UINT |
| 43 | `controlMVLimitsValid` | BOOL |
| 44 | `ctlp_MV1_H` | INT |
| 45 | `ctlp_MV1_L` | INT |
| 46 | `controlMV1LimitStatus` | UINT |
| 47 | `controlMV2LimitStatus` | UINT |

## PWM / alarm / DO (48..63)

| Index | Variable | Source type |
|---:|---|---|
| 48 | `pwmCH1_request` | INT |
| 49 | `pwmCH1_status` | UINT |
| 50 | `pwmCH1_enable` | BOOL |
| 51 | `pwmCH2_request` | INT |
| 52 | `pwmCH2_status` | UINT |
| 53 | `pwmCH2_enable` | BOOL |
| 54 | `MV_CH2` | INT |
| 55 | `MV_CH9` | INT |
| 56 | `ctlp_MV_fan` | INT |
| 57 | `ctlp_DO` | INT |
| 58 | `mylogic1_result` | UINT |
| 59 | `alarmResultValid` | BOOL |
| 60 | `logicResultValid` | BOOL |
| 61 | `doRequest` | INT |
| 62 | `doDecisionReason` | UINT |
| 63 | `doOutputStatus` | UINT |

## 實機初次驗證

斷開加熱負載、保持 Stop。以目前 J-Type (1) 及 PV 約 253 為例，若無其他故障，預期 debugVar[0]=0、[1]=1、[2]=1（穩定掃描）、[3]=1、[4]≈253、[8]=0、[9]=0、[10]=-1000、[11]=12000、[13]=0、[14]=0、[15]=1、[16]=0、[17]=1、[18]=1。

CSV 使用標準 IEC array 型別文字；Corner 實際匯入格式與 BOOL_TO_DINT / UINT_TO_DINT 支援仍須在 PLC 平台重新編譯確認。若 CSV 不接受 array 型別，請在 IDE 變數表以本地 VAR 手動建立 DINT 陣列，範圍 0..63。
