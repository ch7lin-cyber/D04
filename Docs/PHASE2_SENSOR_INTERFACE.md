# D04 Phase 2 — Sensor Input 與 L05 控制許可

> 版本註記：本文保留 Phase 2 當時的介面紀錄；原 L04 FB_checkSensorLimitation 已移至 L03 SVC_AnalogInputConfig，現行接腳及設定流程見新文件。 [PHASE5A_SENSOR_LAYER_CORRECTION.md](PHASE5A_SENSOR_LAYER_CORRECTION.md)
> 型別表更新：原暫定 K/J/T 編碼已過時；依 DTDM04 手冊之現行 0..22 表見 [SENSOR_TYPE_LIMITS.md](SENSOR_TYPE_LIMITS.md)。


基準：branch1 / 64cdafea5428bc36561f97a71c20d6fa1261760a

## 1. 分層與資料流

```mermaid
flowchart TD
    G["External PV_CH1 / SENSORTYPE_CH1"] --> S["L03 SVC_AnalogInput: raw snapshot + status"]
    S --> L["L05 APP_SensorProcessing"]
    L --> T["L04 FB_checkSensorLimitation / FB_sensorTypeCheck"]
    T --> L
    L --> F["L04 FN_sensorLPF (valid sample only)"]
    F --> V["L05 ctlp_PV / sensorInputValid_CH1"]
    V --> C["L05 controlScanPermit / TaskDelegate"]
    C --> P["L04 PID / AT / Ctest"]
    P --> M["L04 FN_outPWM_K"]
    M --> E["L05 final output permission"]
    E --> O["L03 SVC_PWM_Output"]
    O --> H["CH1 heating / CH9 mirror; CH2 reserved (0)"]
    V --> A["Alarm / Logic (valid sample only)"]
    A --> E
```

- L03 保留外部原始數值，不覆寫全域輸入、不進行 LPF 或截限。
- L04 僅提供可重用的範圍查表、型別變更偵測及濾波功能；不決定系統模式。
- L05 負責型別、範圍、濾波後數值的有效性，並決定 PID/AT/Ctest 呼叫與最終 PWM 許可。
- `all_globle.csv` 不變；PID、AT 呼叫介面的所有接腳及接線不變。
- `FB_sensorErrorCheck` 保留舊版檔案但主要 POU 不再呼叫；避免 LPF 之後再以可能已被改變的 PV 判斷錯誤。

## 2. 介面

### L03 SVC_AnalogInput

| Class | Pin | Type | 說明 |
|---|---|---|---|
| VAR_INPUT | PV_IN | INT | 原始外部 PV（包含錯誤碼） |
| VAR_INPUT | sensorType_IN | UINT | 原始 Sensor type |
| VAR_OUTPUT | PV_OUT | INT | 原始 PV snapshot |
| VAR_OUTPUT | sensorType_OUT | UINT | Sensor type snapshot |
| VAR_OUTPUT | dataValid | BOOL | 原始 PV > -32700（舊錯誤碼契約） |
| VAR_OUTPUT | Status | UINT | 0：正常原始字；1：原始錯誤碼 |

`dataValid` 只代表原始字未命中保留錯誤碼；不代表量測新鮮度、支援型別或工程範圍。外部目前沒有 sample sequence / timestamp / 獨立有效旗標，無法確認陳舊資料、通訊中斷、啟動初值或兩個外部欄位是否原子更新。

### L04 FB_checkSensorLimitation

| Class | Pin | Type | 說明 |
|---|---|---|---|
| VAR_INPUT | sensorType | UINT | 型別代碼 |
| VAR_OUTPUT | temperatureTopLimit | INT | 0.1°C 單位上限 |
| VAR_OUTPUT | temperatureBtmLimit | INT | 0.1°C 單位下限 |
| VAR_OUTPUT | Status | UINT | 0：正常；1：不支援型別 |

| Sensor | Type 代碼 | 物理溫度範圍 (°C) | PV/SV 原始範圍 (0.1°C) |
|---|---:|---|---|
| K | 0 | -200 ～ 1300 | -2000 ～ 13000 |
| J | 2 | -100 ～ 1200 | -1000 ～ 12000 |
| T | 3 | -200 ～ 400 | -2000 ～ 4000 |

依使用者確認，PV/SV 固定為 0.1°C，因此直接採用原表乘 10 的界限，不提供可誤設的倍率接腳。未支援型別時兩個 limit 都回傳 0，由 Status 指示失敗，禁止加熱。等完整型別表提供後再擴增。超溫解除門檻沿用原始 350（35.0°C）；Alarm 門檻仍需確認同樣使用 0.1°C 單位。

### L04 FB_sensorTypeCheck

| Class | Pin | Type | 說明 |
|---|---|---|---|
| VAR_INPUT | SensorType | UINT | 本次型別 |
| VAR_INPUT | SensorTypePre | UINT | 上次型別 |
| VAR_INPUT | previousKnown | BOOL | 是否有已知歷史型別 |
| VAR_OUTPUT | typeChanged | BOOL | 歷史已知且型別不同的單次事件 |

L05 保存歷史型別；型別改變視為 configuration change。

## 3. L05 狀態及策略

| sensorInputStatus_CH1 | 說明 |
|---:|---|
| 0 | 有效 PV |
| 1 | 原始 PV <= -32700 |
| 2 | 不支援 Sensor 型別 |
| 3 | 保留（目前不使用） |
| 4 | 原始 PV 超出型別範圍 |
| 5 | LPF 結果超出型別範圍 |

- 原始值 `sensorRawPV_CH1` 保留（不可先經 LPF 或 clipping）。`ctlp_PV` 僅更新為有效 PV；故障期間保存最後有效值（啟動尚未有效時是宣告初值），**不可單獨視為有效輸入**。
- LPF 僅在有效原始樣本上執行；啟動、錯誤恢復、型別變更時，用新有效 PV 初始化濾波歷史，避免混用舊資料。
- 已知範圍時 SV 仍依原策略截限；Alarm 門檻在有效 PV 時截限。此為設定值，不是量測值的截限。
- `systemMode=1`：正常；`2`：Sensor 輸入無效；`3`：原 Alarm 觸發的超溫保護。模式 3 優先於模式 2。
- 輸入失效、設定變更及恢復掃描：`ctlp_runStop=0`、`ctlp_stage=1`、清除 `re_At`、MV1/MV2=0，禁止呼叫 PID/AT/Ctest；恢復後需要外部重新發出 Run/Test 命令。型別改變還會清除 AT_ok；暫時故障不主動清除已完成的調校結果。
- Alarm/Logic 在有效 PV 才執行；失效時暫保留既有 DO 結果（**尚未定義 Sensor Fault DO 策略**）。
- 保留原有 Alarm 觸發超溫條件（加熱請求 > 0 且 ctlp_DO=1），同掃描關閉輸出；解除須有效 raw PV 及 filtered PV 均低於 350、Alarm 結果為 0，且非設定/恢復阻擋掃描。保護解除仍保持 Stop。
- CH1 最終許可需通過有效性、系統模式、Run/Test、正 MV 及 PWM status；CH9 仍鏡射 CH1。CH2 的 PID/AT 冷卻輸出保留運算與診斷，但固定不映射；`ctlp_MV_fan` 未接外部輸出。

## 4. 主機回歸測試

```sh
python -m unittest discover -s Tests -v
```

26/26 測試群組通過（Phase 1 PWM 12 項 + Phase 2 Sensor 14 項）。測試讀取實際 CSV 與 ST，使用有限 ST 子集直譯器；Phase 2 執行整個 L05 scan，外部 LPF、PID、AT、FF、Ctest、Alarm、Logic 使用明確的測試替身。覆蓋：

- 原始錯誤碼保留、錯誤碼邊界、K/J/T 的 0.1°C 單位與上下限、未知型別、型別變更單次事件。
- 正常 PID、濾波、原始超界與濾波輸出超界不發布 PV。
- 任一控制路徑失效停機、恢復重新起動、型別變更停機、0.1°C 邊界驗證、AT 轉 PID、Ctest/Stop。
- 超溫保護及錯誤優先權、Alarm 活動及原始 PV 偏高時保持保護、CH2 固定 0、CH9 鏡射。

測試並非 PLC 編譯或真實外部 FB 驗證，不能證明 PID/AT 的 stage reset 行為或實體停機；目前 repo 沒有這些外部實作。另有 FF 與 MV 加法溢位、DO 極性、輸入更新時序、實際 task 週期、硬體安全機制待驗證。

## 5. 實機匯入及後續

1. 更新 SVC_AnalogInput、FB_checkSensorLimitation、FB_sensorTypeCheck 的 CSV / ST 接腳與 POU_QS5_1 的 CSV / ST。確認平台編譯及 FB 型別/轉型函式支援。
2. 核對 Alarm 單位、完整型別表與錯誤碼的真實規格，驗證外部資料新鮮度及 fault 恢復、PID/AT/Ctest stage 重啟契約。
3. 在未接加熱負載的環境監看 raw/status/valid、ctlp_PV、controlScanPermit、MV_CH1/2/9；確認異常與恢復均符合預期。
4. 下一階段：整合 L03 SVC_DO_Output 與 L05 Alarm/Logic/Sensor fault 的 DO 許可、極性及故障優先權。風扇尚未接線，暫不啟用 CH2。完成整機與硬體保護驗證再帶負載。
