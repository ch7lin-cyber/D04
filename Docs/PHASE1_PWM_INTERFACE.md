# D04 Phase 1 — PWM 功能鏈與介面契約

> Phase 6 版本註記：原本 Phase 1 的比例公式為歷史紀錄。使用者在 Phase 6 確認改為直接限幅，以避免 PID limit 再縮放一次；FN_outPWM_K 的 IN/OUT 接腳不變。 [PHASE6_PLC_INTEGRATION.md](PHASE6_PLC_INTEGRATION.md)

基準：branch1 / e0ea1f3d（2026-12-30）

## 1. 分層與責任

```mermaid
flowchart LR
    C["L04 PID / AT / Ctest"] --> M["L05 MV request"]
    M --> F["L04 FN_outPWM_K"]
    F --> D["L05 PWM request + Status<br/>outputEnable"]
    D --> S["L03 SVC_PWM_Output"]
    S --> O["External MV_CH1 / MV_CH2 (reserved: 0)"]
    O --> P["L05 PWM_PRE<br/>下次掃描"]
    P --> F
    S --> S9["L03 SVC_PWM_Output CH9"]
    S9 --> O9["External MV_CH9（CH1 mirror）"]
```

- L04：不存取全域 I/O，不決定系統狀態。計算 PWM 與 Status。
- L05：組裝 POU、決定輸出許可、每通道保存前次最終映射命令。
- L03：檢查合法範圍及輸出許可，將命令映射至外部 I/O。
- `PWM_PRE` 是上一次映射的軟體輸出命令，不是硬體實際量測回授。
- PID、AT 的 FB Instance、所有接腳名稱、參數及呼叫內容不變。
- `all_globle.csv`、既有 Sensor、Alarm、Logic、DO 及系統模式程式不修改。

## 2. L04：FN_outPWM_K

| Class | Pin | Type | Default | 說明 |
|---|---|---|---|---|
| VAR_INPUT | MV_IN | INT | 0 | 控制器輸出 |
| VAR_INPUT | MV_MAX | INT | 1000 | 輸入上限 |
| VAR_INPUT | MV_MIN | INT | 0 | 輸入下限 |
| VAR_INPUT | PWM_MAX | INT | 1000 | PWM 上限 |
| VAR_INPUT | PWM_MIN | INT | 0 | PWM 下限 |
| VAR_INPUT | PWM_PRE | INT | 0 | 前次最終映射命令 |
| VAR_INPUT | StepEnable | BOOL | FALSE | 每次呼叫的變化量限制 |
| VAR_INPUT | StepSize | INT | 100 | 每次最大變化量（0.1% 單位） |
| VAR_OUTPUT | PWM_OUT | INT | 0 | PWM 請求值 |
| VAR_OUTPUT | Status | UINT | 0 | 計算狀態 |

`PWM` 的單位是 0.1%；1000 = 100.0%。此為原本 POU 的 0..1000 輸出契約。

### 運算規則

1. MV_MAX 必須大於 MV_MIN。PWM 上下限必須在 0..1000，且 MAX >= MIN；等值範圍合法（固定輸出）。
2. StepEnable 為 TRUE 時 StepSize 必須大於 0。
3. 將 MV_IN 限制在 MV_MIN..MV_MAX。
4. `PWM_target = PWM_MIN + ((MV_clamped - MV_MIN) * (PWM_MAX - PWM_MIN)) / (MV_MAX - MV_MIN)`。
   所有中間運算以 DINT 執行，正整數除法捨去小數。即使 MV 的有效範圍為完整 INT，乘積最多 65,535,000，仍在 DINT 正數範圍內。
5. StepEnable 為 TRUE 時向目標移動最多 StepSize，距離不足一步時直接抵達目標。關閉時直接輸出目標。
6. 最後強制套用 PWM 上下限，硬限制優先於 StepSize；例如前次輸出 0 且 PWM_MIN=300，啟用時可能直接跳到 300。
7. 任何設定錯誤，PWM_OUT 回傳 0。每次呼叫皆重新設定 Status，不保留錯誤狀態。

| Status | 定義 | PWM_OUT |
|---:|---|---|
| 0 | 正常（包括 MV clipping） | 運算值 |
| 1 | MV_MAX <= MV_MIN | 0 |
| 2 | PWM 上下限不合法 | 0 |
| 3 | StepEnable 啟用而 StepSize <= 0 | 0 |

若同時有多個錯誤，優先次序依 1 → 2 → 3 回報。FN 不把 MV=0 視為特殊停止命令；當 PWM_MIN>0 時，數學映射仍可能大於 0，由 L05 的 outputEnable 覆蓋。

## 3. L03：SVC_PWM_Output

| Class | Pin | Type | Default |
|---|---|---|---|
| VAR_INPUT | PWM_IN | INT | 0 |
| VAR_INPUT | outputEnable | BOOL | FALSE |
| VAR_OUTPUT | PWM_OUT | INT | 0 |

當 outputEnable 為 TRUE 且 PWM_IN 在 0..1000 範圍內，原樣映射；其餘情況輸出 0。不再執行比例轉換、步進或重複限制。

## 4. L05：POU_QS5_1 接線

| 來源 | L04 Result / Status | L05 Permission | L03 Instance | 外部映射 |
|---|---|---|---|---|
| ctlp_MV1 | pwmCH1_request / pwmCH1_status | pwmCH1_enable | myPWM_Output_CH1 | MV_CH1 (%MW108) |
| ctlp_MV2（PID/AT 冷卻輸出） | pwmCH2_request / pwmCH2_status | FALSE（預留、暫不接） | myPWM_Output_CH2 | MV_CH2 (%MW109)，固定 0 |
| MV_CH1 | 已經是 L03 映射結果 | pwmCH1_enable | myPWM_Output_CH9 | MV_CH9 (%MW116) |

- 每個掃描依序計算 → 決定許可 → 映射 → 更新 MV_CHx_pre。
- CH1 保留原始正 MV 才輸出的政策，另加入 Status=0 條件。零或負 MV 立即斷開輸出，不受 PWM_MIN 與 StepSize 影響。
- 2026-12-31 確認：每個 PID 控制器都有冷卻輸出；CH2_PWM 預留風扇用途，現階段空接。保留 ctlp_MV2、PWM 計算與 Status 供診斷，L05 每次掃描固定令 pwmCH2_enable=FALSE，MV_CH2 與 MV_CH2_pre 均為 0。不得將 ctlp_MV_fan 自動接到 CH2。
- CH9 保持鏡射 CH1 的最終輸出。
- StepEnable 預設 FALSE（與舊呼叫一致）、StepSize 預設 100，可在 L05 每通道各自設定。

## 5. 本階段未納入的安全策略（實機啟用前需確認）

- 本階段為 PWM 介面與數學重構，**不是完整的系統安全修正**。保留原始 systemMode、AT/PID；CH2 輸出依最新確認停用。
- 原始 Sensor error 判斷在 LPF/limitation 之後，可能遮蔽原始錯誤碼。應在後續 L03/L05 dataValid 階段處理；現階段不得宣稱故障輸出已完整驗證。
- 原程式部分 Stop／保護模式只歸零 ctlp_MV1，可能使 ctlp_MV2 保留。CH2 已確認預留 PID 冷卻（風扇）用途，現階段即使 ctlp_MV2 非零亦不輸出。超溫用的 ctlp_MV_fan 仍未映射；未來接上風扇前，須另外定義正常冷卻、超溫強制冷卻與 Sensor 失效時的優先權、輸出許可及安全行為。
- DO_PIN 仍沿用原有 Logic 直接映射；SVC_DO_Output 另待整合。
- PID+FF 加法等前段計算的溢位、控制器重入、輸出硬體極性/斷線行為、實際 task 週期與 PWM 實體輸出仍待 PLC／硬體驗證。軟體命令為 0 不等於已確認實際硬體安全停機。
- 目前另有既存的 FN_sensorLPF、FN_FFcontrol_Linear 外部實作缺失，SENSORTYPE_CH1_pre 的宣告及 sensorType INT/UINT 接腳疑點。此次不變更。

## 6. 驗證與使用方法

在專案根目錄執行（Python 3，無第三方套件）：

```sh
python -m unittest discover -s Tests -v
```

`Tests/test_pwm_chain.py` 讀取實際 CSV、ST 及 L05 最末段的新接線，使用限定的 ST 子集直譯器（非平台編譯器）。輸入、輸出、DINT 中間運算檢查型態及範圍，遇到不支援的語法會失敗。不是單純複製演算法的 Python 替代模型。

| 測試群組 | 驗證內容 | 主機結果 |
|---|---|---|
| test_mapping_vectors | 正常映射、截限、整數精度、固定範圍 | PASS |
| test_full_int_input_span | INT 完整輸入跨度及 DINT 運算 | PASS |
| test_invalid_configuration | 錯誤範圍、StepSize 及 Status 優先順序 | PASS |
| test_step | 上升、下降、貼近目標、步長 | PASS |
| test_hard_bounds_override_step | PWM 硬限優先 | PASS |
| test_monotonicity_and_exact_endpoints | 四組範圍，各 1001 個 MV（合計 4004 筆） | PASS |
| test_gate_and_bounds | L03 禁止輸出及超界值 | PASS |
| test_cooling_request_and_ch1_mirror | CH2 冷卻請求保留但不映射、CH9 鏡射 | PASS |
| test_cooling_reserved_always_disabled | 各模式及舊值殘留時 CH2 仍歸零 | PASS |
| test_zero_or_negative_with_nonzero_minimum | 零、負 MV 不受最小值/步進阻礙 | PASS |
| test_recovery_uses_mapped_history | 停止歸零及重新啟用歷史 | PASS |
| test_invalid_range_and_recovery | 不合法設定歸零及恢復 | PASS |

主機驗證結果：12/12 測試群組通過。此測試只執行 PWM 功能鏈，不執行 PID/AT、Sensor、Alarm 或整個 PLC task。

### 二次開發平台待測

1. 重新匯入 FN_outPWM_K、SVC_PWM_Output 的 CSV 及 ST（接腳已變更）。
2. 更新 POU_QS5_1 CSV 及 ST；確認三個 SVC_PWM_Output FB Instance 建立成功。
3. 編譯確認 IEC 轉型函式 INT_TO_DINT 與 DL_Corner.DINT_TO_INT、FN 的 VAR_OUTPUT 接腳等平台語法支援。
4. 在不接加熱負載的環境，以監看變數驗證 0/500/1000、PWM_MAX=800、StepEnable TRUE、錯誤範圍、CH1/9 的輸出及鏡射、CH2 冷卻請求與固定零輸出。
5. 完成後續 Sensor dataValid、安全狀態及實際風扇輸出路徑確認，且通過整機驗證，再投入實際控制。
