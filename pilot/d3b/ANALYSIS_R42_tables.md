## cells

| DR | 可理解性 | 可管理性 | 意義感 | DR 狀態 | 前次 C 試行（C／M／Me） |
|---|---|---|---|---|---|
| DR01 | 3 | 5 | 棄權（no_goal_value） | abstain | 棄／6／棄 |
| DR02 | 3 | 5 | 棄權（no_goal_value） | abstain | 棄／5／棄 |
| DR03 | 3 | 4 | 棄權（no_goal_value） | abstain | 棄／6／棄 |
| DR04 | 3 | 4 | 棄權（no_goal_value） | abstain | 棄／5／棄 |
| DR05 | 3 | 棄權（hypothesis_only） | 棄權（no_goal_value） | abstain | 棄／棄／棄 |
| DR06 | 5 | 2 | 棄權（no_goal_value） | abstain | 6／棄／棄 |
| DR07 | 5 | 2 | 棄權（no_goal_value） | abstain | 5／棄／棄 |
| DR08 | 5 | 2 | 5 | proposed | 5／棄／5 |
| DR09 | 3 | 4 | 棄權（needs_resolution） | abstain | 棄／5／棄 |
| DR10 | 2 | 2 | 棄權（no_goal_value） | abstain | 棄／棄／棄 |
| DR11 | 3 | 棄權（hypothesis_only） | 5 | abstain | 棄／棄／6 |
| DR12 | 5 | 2 | 棄權（no_goal_value） | abstain | 6／棄／棄 |
| DR13 | 棄權（hypothesis_only） | 棄權（hypothesis_only） | 棄權（no_goal_value） | abstain | 棄／5／棄 |

## rated_justification

| 格 | 級別 | 依據 | 宣告準則（tag） | 引用證據（類別） | 依據性質 | 理由摘要（APPRAISAL） |
|---|---|---|---|---|---|---|
| DR01:C | 3 | T | basis=T main=- central=0 verified=0 open=1 e=1 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. 「系統當晚實際送出的睡前提醒數不得超過該設定值」 is a user-set standing bound the system honours (item e), so the nightly maximum is predictable; no state cue, reason, notice or clarity item (a,b,c… |
| DR01:M | 5 | T | basis=T types=b narrow=0 verified=1 open=1 e=0 efunc=none auto=0 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-M. 「由使用者自行設定（可調高或調低，最少可設為 1 次）」 is one user-operable adjustment (type b), verified by 「設定上限為 N 後…≤ N」 and not a one-shot toggle; the label itself records that E01 supports the… |
| DR02:C | 3 | T | basis=T main=- central=0 verified=0 open=1 e=1 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. 「系統不在該時段以外送出睡前提醒」 with the user-set start time is a standing window the system honours (item e); no a,b,c,f; a bound alone caps at 3. End time and full window are labelled p… |
| DR02:M | 5 | T | basis=T types=b narrow=0 verified=1 open=1 e=0 efunc=none auto=0 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-M. 「使用者可設定睡前提醒的允許時段」 is one user-operable adjustment (type b); the start-time part is verified by 「T 之前送出的睡前提醒數為 0」 and is not a binary toggle. End time is excluded as provisio… |
| DR03:C | 3 | T | basis=T main=- central=0 verified=0 open=1 e=1 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. 「只停止當晚剩餘的睡前提醒，不關閉 App 的其他通知」 states a scope the system honours (item e), so what the pause does and does not affect is predictable; no state cue or notice outside labels (no… |
| DR03:M | 4 | T | basis=T types=c narrow=1 verified=1 open=1 e=0 efunc=none auto=0 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-M. 「提供「今晚暫停睡前提醒」操作」 from the settings page (entry grounded in E13 per the DR) is one user-operable stop (type c), verified by 「睡前提醒送出數為 0，App 其他通知仍可送達」; it is a one-shot toggle… |
| DR04:C | 3 | T | basis=T main=- central=0 verified=0 open=1 e=1 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. 「於次日自動失效，恢復暫停前的提醒設定」 is a DR-stated schedule the system honours (item e), so the end of the pause is predictable. The display of pause state and expected resume time is flag… |
| DR04:M | 4 | T | basis=T types=- narrow=0 verified=1 open=1 e=0 efunc=none auto=1 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-M. 「使用者不需手動重新開啟」 is system-automatic recovery of the prior settings (A), verified by 「期間無任何使用者操作，次一晚的提醒行為與暫停前設定一致」; no user-operable type, so the level is 4. The same text coun… |
| DR05:C | 3 | T | basis=T main=- central=0 verified=0 open=1 e=1 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. Manual opening, preset count and next-day reversion are labelled provisional and excluded. What remains is 「系統不依任何資料自行判定或標記使用者「壓力大」」, verified by 「系統資料中不存在自動壓力判定欄位」: a DR-st… |
| DR06:C | 5 | T | basis=T main=b central=1 verified=1 open=0 e=0 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. 「每則睡眠建議須附帶產生該建議的具體理由，以使用者本人近期紀錄敘述」 is an explicit reason for the system's output (item b), central, verified by 「逐一抽查所有建議類型…理由內容與系統產生建議的實際條件一致」. Level 5. Not 6: reason conte… |
| DR06:M | 2 | N | basis=N types=- narrow=0 verified=0 open=0 e=0 efunc=none auto=0 hyp=0 checked=a,b,c,d,e,A | 無 | documented absence of the dimension's items in the DR's spec… | SOP-M. The non-label core text offers no choice, adjustment, refusal, stop or recovery. Item e (information as resource) is not credited: UR06 only asks the user to know the reason… |
| DR07:C | 5 | T | basis=T main=b central=1 verified=1 open=0 e=0 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. 「設置…「資料來源」區塊，列出產生該建議所用的資料類別」 states the source of the system's output (item b), central, verified by a usability test and a consistency check (「受測者能在詳情頁找到該區塊並說出建議使用的資料類別」).… |
| DR07:M | 2 | N | basis=N types=- narrow=0 verified=0 open=0 e=0 efunc=none auto=0 hyp=0 checked=a,b,c,d,e,A | 無 | documented absence of the dimension's items in the DR's spec… | SOP-M. The block is information to see; UR13 and E07 only ask the user to know which data were used, so item e is not credited and the function is counted in C. No choice, adjustme… |
| DR08:C | 5 | T | basis=T main=f central=1 verified=1 open=0 e=0 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. 「顯示該週每晚實際入睡時間、每晚與目標的差值及一週彙總差距」 presents the feedback in a specific, explicit form (item f), central, verified by 「頁面顯示的每晚差值與彙總值與資料逐筆核算結果一致」 (an accuracy check, not a clarity… |
| DR08:M | 2 | N | basis=N types=- narrow=0 verified=0 open=0 e=0 efunc=none auto=0 hyp=0 checked=a,b,c,d,e,A | 無 | documented absence of the dimension's items in the DR's spec… | SOP-M. The DR displays data and states no choice, adjustment, refusal or recovery. 「使用者自行設定的目標就寢時間」 is a presupposed baseline; no DR clause provides or verifies its setting, so typ… |
| DR08:Me | 5 | U | basis=U tier=S link=R verified=1 open=1 adj=none | E10（goal_value） | evidence-grounded: user goal_value evidence plus appraisal o… | SOP-Me. E10 is in the DR's own evidence list (tier S). 「以使用者自行設定的目標就寢時間為基準，顯示…差值及一週彙總差距」 realizes the weekly progress view against the user's own target (link R), with a verificati… |
| DR09:C | 3 | T | basis=T main=- central=0 verified=0 open=1 e=1 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. 「使用者可選擇睡眠表現的呈現頻率（每日或僅每週）…只在每週回顧時呈現」 is a user-set presentation schedule the system honours (item e), so the cadence is predictable; no state cue, reason, notice or clarity i… |
| DR09:M | 4 | T | basis=T types=a narrow=1 verified=1 open=1 e=0 efunc=none auto=0 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-M. 「使用者可選擇睡眠表現的呈現頻率（每日或僅每週）」 is one user-operable choice (type a); it is binary, so narrow=1 and the level is 4. The seven-day verification partly tests labelled items and depe… |
| DR10:C | 2 | N | basis=N main=- central=0 verified=0 open=0 e=0 hyp=0 checked=a,b,c,f,e | 無 | documented absence of the dimension's items in the DR's spec… | SOP-C. The core text requires suggestion or invitation wording with no imperatives, checked by a tone checklist. That is a style constraint, not a state cue, reason, advance notice… |
| DR10:M | 2 | N | basis=N types=- narrow=0 verified=0 open=0 e=0 efunc=none auto=0 hyp=0 checked=a,b,c,d,e,A | 無 | documented absence of the dimension's items in the DR's spec… | SOP-M. The DR gives the user no choice, adjustment, refusal, stop, recovery or resource; it governs wording only. Documented absence in the DR text. |
| DR11:C | 3 | T | basis=T main=- central=0 verified=0 open=1 e=1 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. The user's own stated reason is not the system's reason (item b), so quoting it is not credited. 「未填寫時不顯示任何理由，系統不自行推測或代填個人理由」, verified by 「未填寫時畫面中無任何個人理由文字」, is a DR-stated… |
| DR11:Me | 5 | U | basis=U tier=S link=R verified=1 open=1 adj=none | E15（goal_value） | evidence-grounded: user goal_value evidence plus appraisal o… | SOP-Me. E15 is in the DR's own evidence list (tier S). 「系統在睡眠建議…中引用使用者原本填寫的理由」 realizes the connection the user asked for, in the user's own wording (link R), verified by 「填寫後建議…顯示… |
| DR12:C | 5 | T | basis=T main=c central=1 verified=1 open=1 e=0 hyp=0 | 無 | theory-informed appraisal of the DR text under the SOP defin… | SOP-C. 「每晚第一則睡前提醒送出前…顯示當晚預定的提醒時間（…變更後更新）」 is an advance notice of the system's behaviour (item c), central, verified by 「顯示的預定時間與當晚實際送出時間一致；…預告已更新」. Level 5. Not 6: update timing a… |
| DR12:M | 2 | N | basis=N types=- narrow=0 verified=0 open=0 e=0 efunc=none auto=0 hyp=0 checked=a,b,c,d,e,A | 無 | documented absence of the dimension's items in the DR's spec… | SOP-M. The notice is information to see in advance; UR11 and E18 ask the user to know and feel prepared, not to carry out or decide a named task, so item e is not credited (it is c… |

## vs_legacy

| 格 | 前次 C 試行 | D3-B | 差 |
|---|---|---|---|
| DR01:M | 6 | 5 | -1 |
| DR03:M | 6 | 4 | -2 |
| DR04:M | 5 | 4 | -1 |
| DR06:C | 6 | 5 | -1 |
| DR09:M | 5 | 4 | -1 |
| DR11:Me | 6 | 5 | -1 |
| DR12:C | 6 | 5 | -1 |
| DR01:C | 棄權 | 3 | — |
| DR02:C | 棄權 | 3 | — |
| DR03:C | 棄權 | 3 | — |
| DR04:C | 棄權 | 3 | — |
| DR05:C | 棄權 | 3 | — |
| DR06:M | 棄權 | 2 | — |
| DR07:M | 棄權 | 2 | — |
| DR08:M | 棄權 | 2 | — |
| DR09:C | 棄權 | 3 | — |
| DR10:C | 棄權 | 2 | — |
| DR10:M | 棄權 | 2 | — |
| DR11:C | 棄權 | 3 | — |
| DR12:M | 棄權 | 2 | — |
| DR13:M | 5 | 棄權 | — |

