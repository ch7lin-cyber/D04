# D04 Phase 3 — DO Output Mapping / L05 Alarm-Logic Decision

基準：branch1 / 970259c6aebcfb98a25ad0db782311d8dce81fee

## 1. 分層及接線

```mermaid
flowchart TD
    S["L05 valid PV / SV"] --> A["L04 Alarm"]
    A --> V["L05 Alarm result valid (0/1)"]
    V --> L["L04 Logic"]
    V --> P["L05 SystemEvent / protection latch"]
    L --> D["L05 APP_DO_Output"]
    V --> D
    S --> D
    P --> D
    D --> M["L03 SVC_DO_Output"]
    M --> X["DO_PIN (%MW91) bits 0..3"]
    P --> H["L05 PWM permission"]
```

- L04 Alarm / Logic 接腳及接線維持原本契約，Alarm 僅於 Sensor PV 有效時呼叫，Logic 僅於 Alarm 結果有效時呼叫。
- L05 每次掃描更新 Alarm/Logic validity；無效時原始結果保留作診斷，不能直接映射。系統保護先於 DO 決策。
- L05 可選 Alarm 或 Logic 作正常 DO 來源。Sensor fault、超溫鎖定與正常輸出來源分離。
- L03 不判斷 Sensor、Alarm、Logic 或系統模式，只檢核輸出許可與 4-bit mask，映射至既有全域 DO_PIN。實體 I/O 地址、PID/AT 呼叫接腳、PWM/CH2 預留策略均不變。
- 原 POU 以 Alarm=0/1 判斷保護，因此暫以二值契約驗證 Alarm 結果；任何非 0/1 的結果不轉 UINT、不呼叫 Logic，且同一掃描停止 MV1/MV2、RunStop，重啟須另發 Run/Test。外部 FB 的真實回傳規格尚待核對。
- Logic 結果為 UINT，只接受 0..15，先驗證再轉 INT。無效 Logic 不影響直接 Alarm 路徑；未新增基於 Logic 結果的加熱保護，原保護由 Alarm 負責。

## 2. L03 SVC_DO_Output

| Class | Pin | Type | Initial Value | 說明 |
|---|---|---|---|---|
| VAR_INPUT | DO_IN | INT | 0 | L05 請求的 4-bit mask |
| VAR_INPUT | outputEnable | BOOL | FALSE | L05 許可 |
| VAR_OUTPUT | DO_OUT | INT | 0 | 最終映射命令 |
| VAR_OUTPUT | Status | UINT | 1 | 映射狀態 |

| Status | 說明 | 結果 |
|---:|---|---|
| 0 | Enable 且 0 <= DO_IN <= 15 | 原樣映射 |
| 1 | Disable（優先於範圍檢查） | 0 |
| 2 | Enable 但 mask 超出 0..15 | 0 |

不保留前次命令，不對非法 mask 做截限、位元遮蔽或溢位轉換。

| 位元 | 數值 |
|---|---:|
| DO0 | 1 |
| DO1 | 2 |
| DO2 | 4 |
| DO3 | 8 |

例如數值 5 代表 DO0 與 DO2 的命令位元為 1。不等於已確認物理腳位為 HIGH 或 relay ON；實際極性由硬體定義。

## 3. L05 設定及診斷

| Variable | Type | Default | 說明 |
|---|---|---:|---|
| doSourceSelect | UINT | 0 | 0：Logic，1：Alarm |
| doSensorFaultMask | INT | 1 | Sensor PV 無效時的 mask；預設 DO0 指示燈 |
| doProtectionOverrideEnable | BOOL | TRUE | 在 systemMode=3 強制獨立 mask |
| doProtectionMask | INT | 1 | 保護鎖定時的 mask；預設 DO0 指示燈 |
| alarmResultValid | BOOL | FALSE | 此掃描 Alarm 結果有效 |
| logicResultValid | BOOL | FALSE | 此掃描 Logic 結果有效 |
| doRequest | INT | 0 | 此掃描請求值 |
| doOutputEnable | BOOL | FALSE | 此掃描允許 L03 映射 |
| doDecisionReason | UINT | 4 | L05 來源或拒絕原因 |
| doOutputStatus | UINT | 1 | L03 映射結果 |

### 優先權（由高至低）

| Reason | 條件 | DO Request / Enable |
|---:|---|---|
| 3 | Mode=3 且啟用超溫 override | doProtectionMask / TRUE |
| 2 | Sensor PV 無效 | doSensorFaultMask / TRUE |
| 7 | 非正常 Mode 1 或保護 Mode 3 | 0 / FALSE |
| 5 | Alarm 結果不合法 | 0 / FALSE |
| 0 | Logic 來源且 Logic 合法 | Logic mask / TRUE |
| 6 | Logic 來源但 Logic 不合法 | 0 / FALSE |
| 1 | Alarm 來源且 Alarm 合法 | Alarm (0 或 1) / TRUE |
| 4 | 來源設定不合法 | 0 / FALSE |

選定故障或保護 mask 後仍由 L03 range check 覆蓋，非法 mask 一律映射 0（Status=2）；不會靜默 fallback 至其他來源。

L05 正常 Alarm/Logic 路徑不依賴 ctlp_runStop、controlScanPermit，Stop 期間仍可警報。Sensor 恢復時 DO 依重新計算的有效 Alarm/Logic 輸出，不因此自動重新啟動加熱。超溫 override 開啟時，即使 PV 無效或 Alarm 清除但 Mode 3 尚未解除，仍以保護 mask 優先；解除當掃描回到有效的正常來源。

### DO0 外接指示燈策略與限制

使用者確認 DO0 為外接燈；依此採用以下預設策略：

| 狀況 | DO_PIN 命令 | 加熱 |
|---|---:|---|
| 正常（含 Stop） | 依選定 Alarm/Logic | 依原許可 |
| Sensor fault | 1（DO0 指示） | 0 |
| 超溫保護鎖定 | 1（DO0 指示） | 0 |
| 保護鎖定期間又發生 Sensor fault | 1（超溫優先） | 0 |
| 異常解除 | 依當下有效 Alarm/Logic | 等待 Run |

- 預設 doSensorFaultMask=1、doProtectionOverrideEnable=TRUE、doProtectionMask=1，故障時只有 DO0 命令位元為 1，DO1..3 命令位元為 0；保留 L05 設定供日後配置。
- 燈採常亮指示（不增加閃爍時序）；超溫期間即使 Alarm 已清除仍保持 DO0 命令，直到 systemMode 解除。實體亮燈極性與接線尚未驗證；命令位元 1 不等於已確認的物理 HIGH 或亮燈。
- 不依 DO 狀態另行控制 CH1/CH2；CH1/9 仍遵循 Phase 2 PWM permission，CH2 冷卻（風扇）仍空接。
- 沒有 DO 實體回授、硬體極性、外部程式寫入權限等資訊，無法確認真正斷電、relay 動作或回授。Alarm/Logic 為外部 FB，需確認 0/1、型別與極性契約。

## 4. 主機測試及 PLC 驗證

```sh
python -m unittest discover -s Tests -v
```

39/39 測試群組通過（Phase 1 12、Phase 2 14、Phase 3 13）。新測試以實際 SVC_DO_Output CSV/ST 及完整 L05 scan 驗證：

- 所有 16 個 mask、disable、超界、狀態優先權。
- 正常 Logic／Alarm 選擇、Stop 仍能報警、invalid source/mode。
- 無效 UINT Logic 防轉換溢位；無效 Alarm 跳過 Logic、同掃描停止加熱。
- Sensor fault 不沿用 stale Logic、恢復後重新計算；合法及非法 fault mask。
- 超溫 override 啟用/停用、鎖定期間 fault 優先權、解除與禁止自動加熱、非法 protection mask。
- DO0 指示燈預設參數，Sensor fault、超溫鎖定、保護解除及加熱停止。

測試用有限 ST 子集直譯器與外部 FB 替身；未執行 PLC 編譯、真實 Alarm/Logic 實作、實際 IO 電氣驗證。

1. 更新 SVC_DO_Output CSV/ST 與主 POU CSV/ST，確認新增 FB instance 及所有接腳可編譯。
2. 在不接負載的環境測試 %MW91 數值、DO0..3 的真實極性/物理動作，並依實際配置設定 fault/protection mask。確認 Alarm/Logic 真實輸出契約。
3. 驗證 Sensor fault、超溫、Stop、恢復、外部寫入時序，不可把軟體 0 直接當作獨立硬體安全保護。
