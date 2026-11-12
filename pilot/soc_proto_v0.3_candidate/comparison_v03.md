# C 與 D 等價準則比較（候選；不複製評分）

## C
- 格狀態：{'eligible': 12, 'calibrate': 7, 'abstain_required': 14, 'conforms': 3, 'off': 1, 'needs_adjudication': 1, 'rated_must_abstain': 1}
- 可提候選的格（依據）：{'T': 5, 'N': 7}
- 邊界格：['DR03:C', 'DR04:C', 'DR05:C', 'DR09:C', 'DR09:Me', 'DR11:C', 'DR13:C', 'DR13:M']
- 現有候選的偏差：{'DR01:M': 1, 'DR03:M': 2, 'DR04:M': 1, 'DR06:C': 1, 'DR08:Me': -1, 'DR09:M': 1, 'DR11:Me': 1, 'DR12:C': 1}
- 評分但規則要求棄權：['DR13:M']
- 帶設計假設標示的 DR：12/13

- DR01：must_remain_abstained；{'C': 'eligible', 'M': 'calibrate', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR02：must_remain_abstained；{'C': 'eligible', 'M': 'conforms', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR03：must_remain_abstained；{'C': 'eligible', 'M': 'off', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR04：must_remain_abstained；{'C': 'eligible', 'M': 'calibrate', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR05：must_remain_abstained；{'C': 'abstain_required', 'M': 'abstain_required', 'Me': 'abstain_required'}；阻擋 ['C', 'M', 'Me']
- DR06：must_remain_abstained；{'C': 'calibrate', 'M': 'eligible', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR07：must_remain_abstained；{'C': 'conforms', 'M': 'eligible', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR08：fully_assessable；{'C': 'conforms', 'M': 'eligible', 'Me': 'calibrate'}；阻擋 []
- DR09：conditional_on_researcher；{'C': 'eligible', 'M': 'calibrate', 'Me': 'needs_adjudication'}；阻擋 ['Me']
- DR10：must_remain_abstained；{'C': 'eligible', 'M': 'eligible', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR11：must_remain_abstained；{'C': 'eligible', 'M': 'abstain_required', 'Me': 'calibrate'}；阻擋 ['M']
- DR12：must_remain_abstained；{'C': 'calibrate', 'M': 'eligible', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR13：must_remain_abstained；{'C': 'abstain_required', 'M': 'rated_must_abstain', 'Me': 'abstain_required'}；阻擋 ['C', 'M', 'Me']
## D
- 格狀態：{'conforms': 20, 'calibrate': 7, 'off': 1, 'rated_must_abstain': 2, 'abstain_required': 6}
- 可提候選的格（依據）：{}
- 邊界格：['DR01:M', 'DR02:C', 'DR11:C']
- 現有候選的偏差：{'DR01:M': 1, 'DR02:C': 2, 'DR03:M': 1, 'DR05:C': 1, 'DR08:C': 1, 'DR09:Me': 1, 'DR11:C': -1, 'DR11:Me': 1}
- 評分但規則要求棄權：['DR04:C', 'DR04:M']
- 帶設計假設標示的 DR：1/12

- DR01：fully_assessable；{'C': 'conforms', 'M': 'calibrate', 'Me': 'conforms'}；阻擋 []
- DR02：fully_assessable；{'C': 'off', 'M': 'conforms', 'Me': 'conforms'}；阻擋 []
- DR03：fully_assessable；{'C': 'conforms', 'M': 'calibrate', 'Me': 'conforms'}；阻擋 []
- DR04：must_remain_abstained；{'C': 'rated_must_abstain', 'M': 'rated_must_abstain', 'Me': 'abstain_required'}；阻擋 ['C', 'M', 'Me']
- DR05：must_remain_abstained；{'C': 'calibrate', 'M': 'conforms', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR06：must_remain_abstained；{'C': 'conforms', 'M': 'conforms', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR07：must_remain_abstained；{'C': 'conforms', 'M': 'conforms', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR08：must_remain_abstained；{'C': 'calibrate', 'M': 'conforms', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR09：fully_assessable；{'C': 'conforms', 'M': 'conforms', 'Me': 'calibrate'}；阻擋 []
- DR10：fully_assessable；{'C': 'conforms', 'M': 'conforms', 'Me': 'conforms'}；阻擋 []
- DR11：fully_assessable；{'C': 'calibrate', 'M': 'conforms', 'Me': 'calibrate'}；阻擋 []
- DR12：must_remain_abstained；{'C': 'conforms', 'M': 'conforms', 'Me': 'abstain_required'}；阻擋 ['Me']

## R1 至 R3 對格狀態的影響（相對 v0.2）
- C DR13 C：eligible → abstain_required（依賴 []）
- D DR01 M：conforms → calibrate（依賴 ['R2']）
- D DR05 M：calibrate → conforms（依賴 ['R2']）
- D DR06 M：calibrate → conforms（依賴 ['R2']）
- D DR07 M：calibrate → conforms（依賴 ['R2']）
- D DR09 M：calibrate → conforms（依賴 ['R2']）

## 等價特徵群（跨案例或有差距或評分與棄權並存）
- comprehensibility {'n_main': 0, 'bound': False, 'central': False, 'verified': False, 'open_dep': False, 'hyp_only': True, 'user_ev': False, 'absence_documented': True}：[['C', 'DR05', None], ['D', 'DR04', 4]]；差距 0；評分與棄權並存 True
- comprehensibility {'n_main': 0, 'bound': True, 'central': False, 'verified': True, 'open_dep': False, 'hyp_only': False, 'user_ev': False, 'absence_documented': True}：[['C', 'DR01', None], ['C', 'DR02', None], ['C', 'DR03', None], ['C', 'DR04', None], ['D', 'DR02', 5], ['D', 'DR08', 4]]；差距 1；評分與棄權並存 True
- comprehensibility {'n_main': 1, 'bound': False, 'central': True, 'verified': True, 'open_dep': False, 'hyp_only': False, 'user_ev': True, 'absence_documented': True}：[['C', 'DR06', 6], ['C', 'DR07', 5], ['C', 'DR08', 5], ['C', 'DR12', 6], ['D', 'DR05', 6], ['D', 'DR10', 5], ['D', 'DR12', 5]]；差距 1；評分與棄權並存 False
- manageability {'n_types': 0, 'auto_recovery': False, 'access': False, 'narrow': False, 'verified': False, 'open_dep': False, 'hyp_only': False, 'user_ev': False, 'absence_documented': True}：[['C', 'DR06', None], ['C', 'DR07', None], ['C', 'DR08', None], ['C', 'DR10', None], ['C', 'DR12', None], ['D', 'DR01', 3], ['D', 'DR05', 2], ['D', 'DR06', 2], ['D', 'DR07', 2], ['D', 'DR09', 2]]；差距 1；評分與棄權並存 True
- manageability {'n_types': 0, 'auto_recovery': False, 'access': False, 'narrow': False, 'verified': False, 'open_dep': False, 'hyp_only': True, 'user_ev': False, 'absence_documented': True}：[['C', 'DR05', None], ['C', 'DR11', None], ['C', 'DR13', 5], ['D', 'DR04', 6]]；差距 1；評分與棄權並存 True
- manageability {'n_types': 1, 'auto_recovery': False, 'access': False, 'narrow': False, 'verified': True, 'open_dep': False, 'hyp_only': False, 'user_ev': True, 'absence_documented': True}：[['C', 'DR01', 6], ['C', 'DR02', 5], ['D', 'DR10', 5]]；差距 1；評分與棄權並存 False
- manageability {'n_types': 1, 'auto_recovery': False, 'access': False, 'narrow': True, 'verified': True, 'open_dep': False, 'hyp_only': False, 'user_ev': True, 'absence_documented': True}：[['C', 'DR03', 6], ['C', 'DR09', 5], ['D', 'DR12', 4]]；差距 2；評分與棄權並存 False
- meaningfulness {'tier': 'S', 'link': 'R', 'verified': True, 'open_dep': False, 'ruled': False}：[['C', 'DR08', 5], ['D', 'DR02', 6], ['D', 'DR10', 6]]；差距 1；評分與棄權並存 False
- meaningfulness {'tier': 'S', 'link': 'R', 'verified': True, 'open_dep': True, 'ruled': False}：[['C', 'DR11', 6], ['D', 'DR09', 6]]；差距 0；評分與棄權並存 False
