# D04 Phase 6 — PLC integration preparation: MV arithmetic and direct limit

基準：branch1 / ab0d7112d23376a41711ac95bfff266096c42258

本階段依使用者確認修正：
1. PID+FF 與 Ctest 的所有超界值直接截限在 0..1000（0.1%），**不因超出 INT 範圍增加 numeric fault 或 Mode 5**。
2. PID limit 與 PWM limit 保留原參數 ctlp_MV1/2_H/L；最終 PWM 改為直接限幅，不做第二次比例映射。
3. 在 L05 呼叫外部控制器前檢查兩組 MV limit，避免將不合法範圍傳入外部 FB。等值範圍合法（CH2 初始 H=L=0 仍合法）。
4. 保留原 PID、AT、Alarm、Logic、Ctest、FF、LPF 呼叫接腳、外部 register map 以及 Sensor Configuration 架構。

## 1. L04 — FN_ControlMV_Normalize

| Class | Pin | Type | 說明 |
|---|---|---|---|
| IN | MV_IN | DINT | 完整的 wide 控制結果 |
| OUT | MV_OUT | INT | 截限在 0..1000 |
| OUT | Status | UINT | 0 正常、1 低於 0、2 高於 1000 |

L05-03 整個 scan 起始時清除 controlMV1Wide。AT 的 INT 輸出擴為 DINT；PID + FF 的兩個 INT 運算元**先分別轉為 DINT，再相加**；Ctest 的 DINT 直接交給 normalize，不先轉 INT。耗用的 DINT 運算範圍：

- INT + INT 最小 -65536、最大 65534，全部在 DINT 範圍。
- Ctest 可能回傳 DINT 全範圍 -2147483648..2147483647；比較後才轉型，任何轉成 INT 的值都在 0..1000。
- controlMV1Wide 保留當次 raw 數值，controlMVStatus 表示 clipping；ctlp_MV1 是正規化後的 request，保護可於 L05-05 歸零。
- Status 1/2 為正常的限幅診斷，不是鎖定故障，不點亮警報燈、不清除 AT_ok。極端正值仍可能要求最大輸出：這是使用者指定的飽和策略，並不表示已能判斷外部 PID/FF/Ctest 演算法的輸出是否可信。Sensor/config/Alarm/Stop 等既有許可仍必須通過。

```iecst
controlMV1Wide := INT_TO_DINT(x := ctlp_MV1)
                + INT_TO_DINT(x := ctlp_FF_MV);
FN_ControlMV_Normalize(
    MV_IN := controlMV1Wide,
    MV_OUT => ctlp_MV1,
    Status => controlMVStatus
);
```

## 2. L04 — FN_outPWM_K：取消二次比例映射

原 Phase 1 是 input range -> PWM range 的線性比例 mapping。同一限值同時傳給 PID 與 PWM 時，MV=800 且 H=800 會被再縮小成 640。新契約保留所有 IN/OUT pin、Status code、StepEnable/StepSize 及最終硬限優先規則，只變更計算：

```
mv_clamped = clamp(MV_IN, MV_MIN, MV_MAX)
pwm_target = clamp(mv_clamped, PWM_MIN, PWM_MAX)
pwm_result = optional_step(pwm_target, PWM_PRE, StepSize)
PWM_OUT = clamp(pwm_result, PWM_MIN, PWM_MAX)
```

無乘除、不作比例轉換。L05 仍使用 MV_MIN=0、MV_MAX=1000；PWM_MIN/MAX 為原 ctlp_MV1/2_L/H。

| MV | PWM_MIN | PWM_MAX | 舊比例結果 | 新直接限幅 |
|---:|---:|---:|---:|---:|
| 500 | 0 | 800 | 400 | 500 |
| 800 | 0 | 800 | 640 | 800 |
| 1000 | 0 | 800 | 800 | 800 |
| 100 | 200 | 800 | 260 | 200 |
| 0 | 200 | 800 | 200（FN） | 200（FN） |

最後一列：L05 的正 MV 許可仍存在，MV=0 或負值時**最終 CH1/9=0**，不因 Min=200 而加熱。StepEnable 為 TRUE 時，實際 PWM 仍按原 StepSize 推進且硬限優先；舊值與新上限不符時硬限可能覆蓋 step。

## 3. L04 — FN_ValidateMVLimits / L05 pre-control

| Pin | Type | 說明 |
|---|---|---|
| MV_MIN | INT | 控制器輸出下限 |
| MV_MAX | INT | 控制器輸出上限 |
| Status | UINT | 0 正常；1 下限超界；2 上限超界；3 下限高於上限 |

兩組控制器輸出限制都須符合 0 <= L <= H <= 1000。即使 CH2 物理風扇未接，這些限值仍傳入 PID/AT，因此在呼叫外部 FB 前先驗證 MV1 及 MV2；不更動其接腳。

L05-02 更新 controlMV1LimitStatus、controlMV2LimitStatus、controlMVLimitsValid。無效時不呼叫 PID/AT/Ctest，systemMode=4（擴充為 Sensor 或 control limit 設定異常），DO0 使用既有 fault mask 且 doDecisionReason=9。Mode 3 既有鎖定優先，修復後需明確再 Run；Alarm/Logic 在有效 PV 與其自身參數有效時仍可運算。PWM 的 Step 設定錯誤仍由 FN_outPWM_K Status 禁止該通道輸出，未更動之前的控制策略。

## 4. Scan 接線

```mermaid
flowchart TD
    A["L05-02 pre-control"] --> L["L04 FN_ValidateMVLimits ×2"]
    L --> B{"L05 controlScanPermit"}
    B -->|true| C["AT / PID+FF / Ctest"]
    B -->|false| Z["Wide MV=0"]
    C --> D["DINT wide MV"]
    D --> N["L04 FN_ControlMV_Normalize"]
    Z --> N
    N --> E["L05-04/05 Alarm and SystemEvent"]
    E --> F["L05-06 DO service"]
    F --> G["L04 FN_outPWM_K direct limit"]
    G --> H["L05-07 final PWM permission"]
    H --> I["L03 SVC_PWM_Output"]
```

DO0：Sensor fault、Sensor config fault、controller limit fault 或超溫保護；CH2_PWM 依前次規格空接、固定 0；CH9 鏡射 CH1。無其他數值超界新增 Mode。外部 I/O 地址不變。

## 5. 主機整合測試計畫與結果

| 測項 | 輸入／操作 | 預期 |
|---|---|---|
| wide PID+FF | 32767+32767、-32768-32768 | raw=65534/-65536，MV=1000/0，無 wrap |
| Ctest DINT full span | 2147483647、-2147483648 | MV=1000/0，Status=2/1 |
| direct PWM limit | H=800、PID MV=800 或 500 | PWM=800 或 500（StepEnable=FALSE） |
| minimum and stop | L=200，MV=100 / 0 | PWM=200 / 0 |
| step | 前次 mapped=0，target=800，step=100 | PWM=100；硬限優先 |
| bad bounds | H=1001、L=-1 或 L>H；任一 CH | pre-control 阻擋、Mode 4、DO0=1、CH1/9=0 |
| bad bounds recovery | 還原合法 H/L 並同 scan 發 Run | 恢復掃描仍 Stop；另外一 scan 明確 Run 才啟動 |
| sensor fault | 有效控制中，使 PV 無效 | 不呼叫 PID/AT/Ctest，輸出歸零 |
| overtemp | saturating positive MV、Alarm=1 | Mode 3、同 scan PWM=0、DO0 保持指示 |
| cooling | MV2 非零 | MV_CH2 固定 0 |
| binding audit | 所有本地 CSV/ST、呼叫具名接腳 | 無缺漏／重複／方向或型別不匹配 |
| drawing | 生成並解碼 7 頁 Draw.io | 與 ST 一致，各 pin reference 及 vertex 界限合法 |

執行：

```sh
python Tools/check_project_interfaces.py
python Tools/generate_l05_diagrams.py --check
python Tools/run_phase6_checks.py --report
```

73/73 host test groups PASS。靜態檢查 13 份 CSV、11 組 local CSV/ST、73 個唯一全域 word、147 個 POU 宣告、16 處本地呼叫與 89 個 pin binding。完整逐項報告：[PHASE6_HOST_TEST_REPORT.md](PHASE6_HOST_TEST_REPORT.md)。

外部實作不在 repo：FN_sensorLPF、AT、PID、FN_FFcontrol_Linear、Ctest、Alarm、Logic（7 個 call sites）。主機測試使用外部替身；本地寬化不能修正這些外部函式**內部**可能發生的 overflow、錯誤碼或型別轉換。FB_sensorErrorCheck 和 FN_MAX_min 為目前 L05 未使用的舊功能塊，保留檔案作相容，不將其當作有效 Sensor 驗證鏈。

## 6. PLC 匯入與硬體驗證計畫（未執行）

| 順序 | 操作 | 驗收條件 |
|---:|---|---|
| 1 | 匯入 FN_ControlMV_Normalize、FN_ValidateMVLimits、更新 FN_outPWM_K CSV/ST | 所有宣告、轉型、local FN 呼叫編譯成功 |
| 2 | 匯入 POU_QS5_1 CSV/ST 及 Phase 1～5A SVC/FB；連結現有 DLL/FB libraries | PID/AT 接腳不變；確認外部真實 pin types、IN_OUT、library versions |
| 3 | 不接負載，監看 controlMV1Wide、controlMVStatus、ctlp_MV1、pwmCH1_request、MV_CH1/2/9 | 0/500/800/1000，限幅、step、Stop 與 Mirror |
| 4 | 用可控測試來源驗證 wide MV、invalid H/L、PV error、type change、Alarm | 依第 5 節測試表，確認每 scan 行為及故障恢復需 Run |
| 5 | 實際平台監看 DO_PIN、實體 DO0 及 PWM，CH2 維持空接 | 核對實體極性、指示、斷線、實際 task 週期 |
| 6 | 核對 Alarm Mode 與 Sensor Type 上游寫入 ACK/sample freshness、PID/AT stage restart 行為 | 實際規格與時序相符，記錄實機結果 |

目前沒有 PLC 工具鏈／硬體，未執行實機編譯與測試，亦未以 Draw.io 真實引擎開啟圖面。主機的綠色測試不代表 PLC 或獨立安全硬體驗證通過；不得將軟體命令 0 當成已確認的物理斷電。
