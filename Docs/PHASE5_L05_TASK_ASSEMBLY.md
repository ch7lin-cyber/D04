# D04 Phase 5 — L05 Task Assembly

> Phase 6 版本註記：Phase 6 已增加 CV/MV 數值限幅及控制上下限驗證；目前圖面和 Pin Map 以最新生成版為準。 [PHASE6_PLC_INTEGRATION.md](PHASE6_PLC_INTEGRATION.md)

> 版本註記：本文記錄 Phase 5 重構當時的基準與 SHA-256；Phase 5A 已調整 Sensor Configuration 分層與接線。Draw.io / Pin Map 為最新自動生成版，請以新文件及現行程式為準。 [PHASE5A_SENSOR_LAYER_CORRECTION.md](PHASE5A_SENSOR_LAYER_CORRECTION.md)

基準：branch1 / 85853591d5e40568686bb80267c68deb41dc0686

本階段只整理 `POU_QS5_1.txt` 的責任區塊、縮排、註解、圖面及驗證；不重排可執行語句、不變更變數宣告或控制行為。所有 APP 名稱代表同一 L05 POU 內的責任區塊，**不是額外的 Task 或已獨立建立的 FB**。L04 可重用 FB/FN、L03 SVC 與 `all_globle.csv` 維持不變。

## 1. Task Sequence

每次掃描固定依下列順序執行；Task 的實際週期由 PLC 設定，不能從本 repo 的宣告推定。

```mermaid
flowchart TD
    A["L05-00 APP_SensorConfiguration"] --> B["L05-01 APP_SensorProcessing"]
    B --> C["L05-02 APP_TaskDelegate_PreControl"]
    C --> D["L05-03 APP_ControlLoop"]
    D --> E["L05-04 APP_AlarmLogic"]
    E --> F["L05-05 APP_SystemEvent"]
    F --> G["L05-06 APP_DO_Output"]
    G --> H["L05-07 APP_PWM_Output"]
    H -. next scan .-> A
```

| Section | 主要責任 | L04/L03 呼叫 | 結果 |
|---|---|---|---|
| 00 APP_SensorConfiguration | 驗證 staged bundle，有 Apply 才寫入 | L04 FB_checkSensorLimitation、FB_USER_configSensor（request instances） | current Type/SV/Alarm、ApplyStatus |
| 01 APP_SensorProcessing | 原始快照、type change、active config validity、LPF | L03 SVC_AnalogInput；L04 FB_sensorTypeCheck、FB_checkSensorLimitation、FB_USER_configSensor、FN_sensorLPF | PV、sensorInputValid、sensorConfigValid |
| 02 APP_TaskDelegate_PreControl | 決定 sensor/config fault、恢復／type change 與 Run 許可 | 無 | systemMode、controlScanPermit、transition block |
| 03 APP_ControlLoop | re-AT；按許可選 AT、PID+FF、Ctest 或零 MV | L04 外部 AT、PID、FN_FFcontrol_Linear、Ctest | MV1/MV2、stage、AT_ok |
| 04 APP_AlarmLogic | 有效 PV/config 才呼叫 Alarm；Alarm 結果合法才呼叫 Logic | L04 外部 Alarm、Logic | ctlp_DO、mylogic1_result、各自 validity |
| 05 APP_SystemEvent | 當次 Alarm 結果異常、超溫進入／解除；停止控制 | 無 | 最終 mode、RunStop、MV1/MV2、fan 診斷 |
| 06 APP_DO_Output | 保護優先權、Normal source、mask / enable | L03 SVC_DO_Output | DO_PIN (%MW91) |
| 07 APP_PWM_Output | FN 計算、L05 許可、最終映射／前次歷史 | L04 FN_outPWM_K ×2；L03 SVC_PWM_Output ×3 | MV_CH1、MV_CH2、MV_CH9 |

05 必須在 06、07 前完成；02 的 controlScanPermit 只是**控制前許可**，不是最後的實體輸出許可。05 可再清除 MV/RunStop，07 還必須檢查當次最後的 mode 與 PWM Status。

## 2. 接線圖（可編輯 Draw.io）

- [L05_TASK_ASSEMBLY.drawio](L05_TASK_ASSEMBLY.drawio)：7 個分頁，圖色 L03 藍、L04 綠、L05 紫、錯誤／保護紅、I/O／結果灰。
    1. Task Sequence
    2. Configuration Request Pins
    3. Sensor Processing Pins
    4. Control Loop Pins
    5. Alarm / Logic Pins
    6. DO / PWM Output Pins
    7. System Mode & Output Priority
- [L05_PIN_MAP.md](L05_PIN_MAP.md)：從實際 ST 擷取 19 個 call sites 的完整具名接腳、方向符號和變數對照及 binding type。兩次 FN_outPWM_K 各自列出，不能混用 CH1/CH2。
- 圖面中左右端點連線表示每個 pin 的 ST binding，並非額外 POU/Task 之間的物理連線。外部 FB 真實宣告未提供，`:=` 表示供值或 IN_OUT；已知 stage/history 依既有主機替身標出雙向，實際 IN_OUT 類別須以 PLC library 核對。

以 diagrams.net / draw.io 開啟該 .drawio；若修改 ST 接線，重新產生圖面及接腳表：

```sh
python Tools/generate_l05_diagrams.py
python Tools/generate_l05_diagrams.py --check
```

生成器只使用 Python 標準函式庫。測試驗證檔案與 ST 一致、Draw.io 壓縮頁面可解碼、所有 edge reference 存在且 vertex 位於畫布內；本環境未安裝 Draw.io 桌面程式，未以實際 Draw.io 引擎開啟匯入確認。

## 3. 跨 scan 狀態及輸出契約

- Sensor previous type/known、LPF history、AT_ok、ctlp_stage、systemMode、ApplyStatus 與前次映射 PWM 維持原本的保存及更新位置。
- input/config/current Alarm validity 每次 scan 重算；故障及恢復掃描停止加熱。不支援型別、非法 active config 不進入控制。
- Mode 3 優先於 mode 2/4；保護鎖定解除須有效 PV/config/Alarm、非 transition、raw 和 filtered PV 均小於 350、Alarm=0。解除後仍需明確 Run。
- DO0 預設指示 Sensor/config fault 或超溫；CH2_PWM 冷卻風扇空接，固定映射 0；CH9_PWM 為 CH1 最終映射 mirror。
- `DO_PIN`、`MV_CH1`、`MV_CH2`、`MV_CH9` 每次 scan 各由一個 L03 SVC 輸出接腳寫入。L05 不再直接寫這四個映射變數；`SENSORTYPE_CH1` 仍在成功 Apply 時寫入（Phase 4）。
- 無效 Alarm 結果可在控制呼叫之後、輸出映射之前關閉加熱；不能宣稱 PID/AT 在該 scan 未執行。

## 4. 回歸驗證

```sh
python -m unittest discover -s Tests -v
```

57/57 主機測試群組通過：Phase 1～4 的 49 項，Phase 5 新增 6 項 Task Sequence 與 2 項圖面一致性／結構驗證。

Task Sequence 使用 trace wrapper 捕捉每個實際 ST 呼叫，包括 L03、L04 本地及外部替身：

- Section 標籤順序、單一映射 writer。
- AT 完成後下一 scan PID+FF；Alarm/Logic 在 control 後。
- 設定 Apply 先於 snapshot，type change 阻擋 control。
- Ctest / Stop 仍可執行有效 Alarm。
- Sensor/config fault 時依舊執行所有輸出 mapping。
- 同 scan 超溫觸發先於 DO、PWM mapping。

與基準逐 token 等價檢查：移除 `//` 註解及 whitespace 後，兩版可執行 ST 字串完全相同，SHA-256 為
`7f82ea8f71eff1618e8cab7e3ce6b5e91cbc4fffc2da2c4a51728131a986c2f5`。
POU CSV 及其他功能塊不變，PID/AT 呼叫所有實際接線相同。

## 5. Phase 6 待做（不視為已驗證）

- 匯入真實二次開發平台 PLC、編譯，核對外部 FB pin 類型與 stage 重啟契約。
- 核對 Alarm Mode 實際規則、Sensor Type 的上游寫入確認與樣本新鮮度；目前 Phase 4 以絕對溫度 0.1°C、H >= L 驗證。
- 核對 PID+FF 的 INT 加法溢位、Ctest DINT→INT、真正 task 週期、輸出極性與設備斷線行為。這些是既有待測項目，Phase 5 未改演算法。
- 在不接加熱負載的環境驗證 DO0、CH1/CH9、CH2=0、故障與恢復。主機測試不替代實際 PLC/硬體或獨立安全保護驗證。
