# D04 Phase 5A — Sensor Configuration layer correction

> Phase 6 版本註記：Phase 6 在 L05-02、03、06、07 增加控制上下限驗證、wide MV 正規化及直接 PWM 限幅；Sensor configuration 分層維持本文件的方案。 [PHASE6_PLC_INTEGRATION.md](PHASE6_PLC_INTEGRATION.md)

基準：branch1 / 42294a5df28d413e1fc650ad7580228709a50987

依使用者確認，Sensor Type 設定與 D04 專用支援型別／量測範圍屬於 Analog Input Service，而非通用 L04 FB。調整分層後保留 Phase 4 的設定驗證與 Phase 5 的八階段 scan 順序。

## 1. 分層與檔案遷移

| 原檔案／類型 | 新檔案／類型 | Layer | 責任 |
|---|---|---|---|
| FB_/FB_checkSensorLimitation.CSV/.txt | SVC_AnalogInputConfig.csv/.txt | L03 | D04 型別 capability、engineering range lookup、經 L05 許可的 Sensor Type mapping |
| FB_/FB_USER_configSensor.CSV/.txt | FB_/FB_ValidateControlConfig.CSV/.txt | L04 | 通用 SV / Alarm H/L 範圍及順序驗證 |
| SVC_AnalogInput.csv/.txt | 不變 | L03 | 讀取 raw PV 與 Type、raw validity |
| FB_/FB_sensorTypeCheck.CSV/.txt | 不變 | L04 | 通用目前／前次型別比較（不存取裝置） |
| POU_QS5_1 | 變更上述 instance、接線與 staged snapshot | L05 | 驗證順序、Apply 許可、狀態與控制決策 |

舊的兩組 CSV/ST 檔案已由新名稱取代，不再留在 L04 目錄內。既有外部呼叫若仍使用舊 FB 名稱，必須改用新的服務／驗證器。歷史版本可從 Git commit 取得。PID／AT、Alarm／Logic 接腳以及 all_globle.csv 均不變。

## 2. L03 — SVC_AnalogInputConfig

| Class | Pin | Type | Default | 說明 |
|---|---|---|---|---|
| IN | sensorType | UINT | 0 | 要查詢／套用的 Sensor Type |
| IN | currentSensorType | UINT | 0 | 未套用時保留目前 Type |
| IN | applyEnable | BOOL | FALSE | L05 授權 |
| OUT | sensorType_OUT | UINT | 0 | 查詢／無效時為目前 Type；已授權及支援時為新 Type |
| OUT | temperatureTopLimit | INT | 0 | 上限（0..17：0.1°C；18..22：顯示整數） |
| OUT | temperatureBtmLimit | INT | 0 | 下限（0..17：0.1°C；18..22：顯示整數） |
| OUT | Status | UINT | 1 | 0 支援／1 不支援 |

現行型別表已依 DTDM04 手冊補齊 0..22，修正 J=1、T=2、E=3。詳見 [SENSOR_TYPE_LIMITS.md](SENSOR_TYPE_LIMITS.md)。不支援型別輸出 bounds=0、Status=1，且不得把不支援的型別當成 K。

查詢 `applyEnable=FALSE` 時，即使 requested Type 合法，sensorType_OUT 仍為 currentSensorType；L05 query instance 的輸出只接內部 echo，不接全域。只有 L05 授權且 type 支援才產生新 Type 的映射命令。

此服務無直接的全域 I/O 存取、不驗證 SV/Alarm、不決定 Run、Stop 或 System Mode。

## 3. L04 — FB_ValidateControlConfig

保留 Phase 4 參數與行為；不再使用 Sensor 專用命名，亦不知道 K/J/T 編碼。

| Status | 意義 |
|---:|---|
| 0 | 全部合法 |
| 1 | supplied range unavailable |
| 2 | supplied lower >= upper |
| 3 | SV 超界 |
| 4 | Alarm H 超界 |
| 5 | Alarm L 超界 |
| 6 | Alarm H < Alarm L |

輸入仍為 rangeStatus、rangeLow、rangeHigh、SV_IN、alarmH_IN、alarmL_IN；輸出 configValid、Status。L04 不存取全域，不寫入實體 Sensor Type，不含任何 Sensor Type 表。同樣可供其他具有合法範圍的控制迴路使用。

## 4. L05 接線順序

```mermaid
flowchart TD
    A["L05 APP_SensorConfiguration: capture request"] --> B["L03 myAnalogInputConfigReq_CH1 — query only"]
    B --> C["L04 myControlConfigReq_CH1 — validate SV / Alarm"]
    C --> D{"L05 accepted?"}
    D -->|no| E["Reject: preserve all current settings"]
    D -->|yes| F["L03 myAnalogInputConfigApply_CH1 — authorized type mapping"]
    F --> G["SENSORTYPE_CH1 / %MW50"]
    F --> H["L05 commit SV / Alarm if mapping status OK"]
    E --> I["L03 SVC_AnalogInput snapshot"]
    H --> I
    I --> J["L03 myAnalogInputConfigActive_CH1 — query only"]
    J --> K["L04 myControlConfigActive_CH1"]
    K --> L["L05 pre-control: input/config validity"]
```

- Apply scan 先擷取 staged 四欄位至內部 snapshot，後續驗證／套用使用同組值。外部仍需協調 staging 寫入與 Apply，不屬於跨 task 的原子操作。
- 接受 request 後，L05 呼叫 L03 Apply instance，只有該 instance 的 sensorType_OUT 映射至既有外部 SENSORTYPE_CH1（%MW50）；不再有 L05 直接賦值。合法時再更新 SV/Alarm；若服務異常回傳不支援，保留目前 Type／SV／Alarm 並回報錯誤。
- Active query 及 request query 不會寫入外部 Sensor Type；Active config 仍每 scan 檢查外部變更。
- type change 仍清除 AT_ok、停止控制並等待 Run；invalid input/config 與超溫優先權不變。DO0 仍為指示燈，CH2_PWM 仍預留風扇、固定 0。
- L03 映射為外部暫存器命令，不代表實體 ADC 已切換量測型別或新 type 的樣本已送達；未新增硬體 ACK / sample freshness。

## 5. 圖面與驗證

- [L05_TASK_ASSEMBLY.drawio](L05_TASK_ASSEMBLY.drawio)：7 頁，L03 AnalogInputConfig 以藍色標記、L04 ValidateControlConfig 綠色，更新 Task 00/01 與實際接腳。
- [L05_PIN_MAP.md](L05_PIN_MAP.md)：20 個實際 call sites，包含三個 L03 Config instance。
- [Tools/generate_l05_diagrams.py](../Tools/generate_l05_diagrams.py)：從 ST 重新產生圖面與實際接腳表。

```sh
python -m unittest discover -s Tests -v
python Tools/generate_l05_diagrams.py --check
```

61/61 主機測試群組通過（Phase 5 既有 57 項更新接線與圖面、新增 4 項）；涵蓋查詢不映射、僅支援且授權者可映射、非法 Apply 不呼叫映射、有效 Apply 順序及 snapshot 附合，以及既有 fault/recovery、PWM/DO、控制模式與圖面完整性驗證。L05-02 至 L05-07 的程式內容未修改。

## 6. Phase 6 待驗證

仍需實際 PLC 匯入、型別／接腳驗證、編譯與整機測試。需確認 Sensor Type 寫入和實體量測時序、Alarm Mode、外部 FB 契約、PID+FF 溢位及 Ctest DINT→INT 轉型、DO/PWM 實體極性；未以 Draw.io 真實引擎開啟圖面。主機測試不替代硬體驗證。
