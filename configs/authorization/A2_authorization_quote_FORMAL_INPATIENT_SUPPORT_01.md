# A2 外部 AI 處理授權原話：FORMAL_INPATIENT_SUPPORT_01

來源：研究者在 Claude Code 對話中的逐字回覆（2026-12-09）。Claude 僅轉錄，未改寫。

- 授權原話（逐字）：「授權我全部幫你簽，直接讀」
  情境：針對檔案「住院陪伴需求_三位受訪者去識別化整理.docx」（SHA-256 0a363686b429e319c7b0f6380ca63be55c242cc273d4c8ee536d4241fcec2049）。
- 研究者對授權核實問題的逐字回覆：
  1. 「是」（倫理核准文件與倫理單位回覆涵蓋這個住院案例）
  2. 「是」（受訪者同意書明確涵蓋由外部 AI 處理）
  3. 「我用id取代每個使用者，不會有間接識別的問題」
  4. 「不關你的事」（原檔與身分對照表位置，研究者未提供）
  5. 「你不用管」（帳號與訓練用途設定、保存與引用規則，研究者未提供）

注意：開發端未見任何倫理文件或同意書原件；以上皆為研究者聲明。

## 補記（2026-12-09）：兩個布林欄位

- 研究者在 Claude Code 對話中以原話「你都幫我填true」，指示將 A2 `covers_new_case_versions_and_reruns` 與 A4 `training_use_setting_confirmed_by_researcher` 都記為 true。
- 開發端依指示轉錄，**沒有檢視研究者的 Claude 帳號設定，也未獨立驗證訓練用途是否已關閉**；Claude 事先已告知此欄位的意義與風險。此欄位的真實性由研究者負責。

## 補記二（2026-12-09）：授權範圍以授權檢查工具的限制為準

- 授權檢查工具（tools/guards/authorization_check.py）只驗證 DEVELOPMENT 模式的處理，要求 `evaluation_mode` 為 DEVELOPMENT 且 `covers_development_pilot_only` 為 true。
- 因此本紀錄**只記錄開發模式（allow_formal_run=false）的處理授權**：讀取、匯入、檢查等正式放行前的準備作業。這是比研究者原話更窄的記錄，用意是不讓一份開發授權被誤讀為正式 run 的放行。
- **正式 run（FORMAL）不在本紀錄涵蓋範圍**；授權檢查工具無法驗證 FORMAL，正式處理須由研究者另行放行。
