# D04 Phase 4 — Sensor Configuration / validation and apply

> 版本註記：本文保留 Phase 4 當時的介面紀錄；FB_USER_configSensor 已更名為 L04 FB_ValidateControlConfig，Sensor Type 查詢與授權映射改由 L03 SVC_AnalogInputConfig；現行接線見新文件。 [PHASE5A_SENSOR_LAYER_CORRECTION.md](PHASE5A_SENSOR_LAYER_CORRECTION.md)
> 型別表更新：原暫定 K/J/T 編碼已過時；依 DTDM04 手冊之現行 0..22 表見 [SENSOR_TYPE_LIMITS.md](SENSOR_TYPE_LIMITS.md)。


基準：branch1 / b7f7e6f325a64d4efb63ec545ebfebf64d5a19a8

## 1. 分層

```mermaid
flowchart TD
    R["L05 staged request: Type / SV / Alarm H / Alarm L + Apply"] --> T["L04 FB_checkSensorLimitation"]
    T --> V["L04 FB_USER_configSensor"]
    R --> V
    V --> A{"L05 apply accepted?"}
    A -->|yes| C["L05 writes current configuration"]
    A -->|no| X["Keep current configuration; return error"]
    C --> S["L03 SVC_AnalogInput snapshot"]
    E["External direct Sensor Type / current values"] --> S
    S --> B["L04 range lookup + configuration validation"]
    B --> P["L05 sensorConfigValid + sensorInputValid"]
    P --> D["L05 TaskDelegate: Run / Stop / AT / PID / Ctest"]
    P --> L["Alarm / Logic / DO0 fault indicator"]
    D --> W["L03 SVC_PWM_Output"]
    L --> O["L03 SVC_DO_Output"]
```

原 FB_USER_configSensor 直接按 channel 1..16 寫 SENSORTYPE 全域，且未驗證型別。現在改成純 L04 驗證器，不存取全域、不修改設定值、不改變系統狀態。L05 保有寫入與 Task 安排權。

本階段只整合已有控制迴路的 CH1。其他 15 個 Sensor Type 全域的宣告、地址及數值不由此次程式修改；如果其他專案有呼叫舊 FB_USER_configSensor(channel,sensorType,rtn)，屬於接腳不相容的變更，需改用驗證器及對應通道的 L05 寫入流程。PID／AT 原有 FB 呼叫與接腳不變。

## 2. L04 純驗證器 FB_USER_configSensor

| Class | Pin | Type | 說明 |
|---|---|---|---|
| IN | rangeStatus | UINT | FB_checkSensorLimitation 的 status |
| IN | rangeLow | INT | Sensor 下限，0.1°C |
| IN | rangeHigh | INT | Sensor 上限，0.1°C |
| IN | SV_IN | INT | SV，0.1°C |
| IN | alarmH_IN | INT | 高門檻，0.1°C |
| IN | alarmL_IN | INT | 低門檻，0.1°C |
| OUT | configValid | BOOL | 全部設定合法 |
| OUT | Status | UINT | 第一個錯誤原因 |

| Status | 定義 |
|---:|---|
| 0 | 全部合法 |
| 1 | Sensor range lookup 失敗（不支援的型別） |
| 2 | Sensor limits 不合法（Low >= High） |
| 3 | SV 超出 Sensor limits |
| 4 | Alarm H 超出 Sensor limits |
| 5 | Alarm L 超出 Sensor limits |
| 6 | Alarm H < Alarm L |

依上表順序檢查；同時多項錯誤只回報第一項。上下限皆為 inclusive；Alarm H = L 允許。沿用 K/J/T 的查表（0/-2000..13000；2/-1000..12000；3/-2000..4000）；未支援型別不接受，不重複定義 Sensor 範圍。

**Alarm 暫定契約：** 目前以絕對溫度 0.1°C 驗證 H/L 且 H >= L，不新增 Alarm Mode 的解讀。外部 Alarm FB 若存在偏差模式、互斥或特殊門檻，必須依真實 mode 規格擴充驗證，不能將本規則視作完整 Alarm 參數規格。

## 3. L05 Transaction：先驗證整組，再套用

| Variable | Type | Initial Value | 用途 |
|---|---|---:|---|
| sensorConfigReqType_CH1 | UINT | 0 | staged type |
| sensorConfigReqSV_CH1 | INT | 1300 | staged SV |
| sensorConfigReqAlarmH_CH1 | INT | 1750 | staged Alarm H |
| sensorConfigReqAlarmL_CH1 | INT | 100 | staged Alarm L |
| sensorConfigApply_CH1 | BOOL | FALSE | 完整 staging 後設定 TRUE |
| sensorConfigApplyDone_CH1 | BOOL | FALSE | 完成掃描 pulse |
| sensorConfigApplyStatus_CH1 | UINT | 65535 | 最後一次 Apply status；65535 未執行 |
| sensorConfigReqValid_CH1 | BOOL | FALSE | 最後一次 request 驗證結果 |
| sensorConfigValid_CH1 | BOOL | FALSE | 每 scan 的目前設定 validity |
| sensorConfigStatus_CH1 | UINT | 1 | 每 scan 的目前設定 status |

操作：

1. 填入四個 staged 變數（完整 bundle；不只填想改的欄位）。
2. 寫入 sensorConfigApply_CH1=TRUE；L05 讀取相同 requested type 的查表結果、驗證完整 bundle。
3. Status=0 才將 SENSORTYPE_CH1、ctlp_SV、myAlarmH_value、myAlarmL_value 全部套用。若失敗，四個 current 值完全保留。
4. Apply 在該次掃描被消耗並歸 FALSE，Done 為一次掃描的 pulse；Status 與 ReqValid 留存直到下一次 Apply，便於慢速 HMI 讀取。
5. 成功變更 type 時，重用 type-change 保護邏輯，包含首次掃描由 Apply 主動變更 type 的情況。停止控制、清除 AT_ok、初始化濾波，等待重新 Run。合法的同 type SV/Alarm 設定允許原控制繼續，不額外強制 AT。

這裡的「整組套用」指同一個 L05 scan 在完成驗證後才依序寫入所有欄位，並非跨 task/通訊的硬體原子操作。外部寫入端必須避免在 Apply 期間改動 staged/current 值。現有介面不提供 Sensor 上游寫入確認、sample sequence 或時間戳；不能保證 type 寫入已由量測裝置接受，也不能保證切換後讀到的是新型別的第一筆量測。

## 4. 目前設定與請求設定的區分

Phase 2 原以 FN_MAX_min 自動截限 SV 與 Alarm H/L。Phase 4 移除這三處截限呼叫，但保留共用 FN_MAX_min 檔案。

- 無效 staged request 且現有設定仍合法：拒絕新設定，原控制可繼續；錯誤在 ApplyStatus。
- 外部直接修改 SENSORTYPE 或 current SV/Alarm：每 scan 重新驗證。無效 current 設定保留原值供診斷、停止控制，不自動換算/修改或還原 type。
- PV validity 與 config validity 互相獨立；正常 Sensor PV 不代表合法 SV/Alarm。
- 無效 active config 不進入 PID/AT/Ctest/Alarm/Logic；DO0 指示配置錯誤（沿用 doSensorFaultMask 預設 1，doDecisionReason=8）。

### 系統模式

| systemMode | 定義 |
|---:|---|
| 1 | 正常控制 |
| 2 | Sensor input 無效 |
| 3 | 原超溫保護鎖定 |
| 4 | Sensor Configuration 無效（新增） |

優先次序：現有 mode 3 鎖定 > sensor input fault > configuration fault > 正常。相應 Mode 2 或 4 恢復時，令 RunStop=0、Stage=1、MV1/MV2=0、清除 re_AT，需明確重新 Run。有效 config 也不能強制解除超溫鎖定；解除還需符合原 PV/Alarm 門檻及 current alarmResultValid。

CH2 冷卻風扇仍未接、固定映射 0；DO0 超溫期間常亮命令優先於其他故障。DO 物理極性與安全硬體均待驗證。

## 5. 範例

原 K 型，SV=10000（1000.0°C）、Alarm H=12000（1200.0°C）。

| 操作 | 結果 |
|---|---|
| staged T 型 (3)，SV=10000，Apply | Status=3；拒絕整組，保留 K 與原設定 |
| 外部直接改為 T 型 (3) | configuration status=3、Mode 4、禁止加熱、DO0=1；不改原 SV/Alarm |
| staged T 型 (3)、SV=2500、H=3500、L=100，Apply | 成功；若從故障恢復或 type 改變仍需 Run |
| 正常狀態 staged 同 type、合法新 SV | Apply 成功，原控制仍可運作 |

## 6. 測試與匯入

```sh
python -m unittest discover -s Tests -v
```

49/49 主機測試群組通過；舊 39 項與新 10 項（舊測試中的 SV clipping 預期改為合法 SV 邊界檢查，另以新測試驗證非法 SV 不被 clipping）。

新測試讀實際 FB_USER_configSensor CSV/ST 與完整 L05 scan，驗證合法邊界、各錯誤及優先權、staging 不自動套用、Apply 消耗/狀態保留、拒絕完整 bundle、type change 停止/重新 AT、外部直接 type/config 無效、三種控制路徑停止、有效 Apply 不解除 sensor/超溫 fault。

待 PLC 匯入、編譯、驗證外部 FB 真實 mode 契約、0.1°C 單位及外部 SENSORTYPE 寫入/同步權限；在不接加熱負載下確認指示燈及 PWM。這些主機測試不代表完成實機或獨立安全保護驗證。
