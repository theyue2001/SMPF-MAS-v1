## C
- 格狀態：{'eligible': 13, 'calibrate': 7, 'abstain_required': 13, 'conforms': 3, 'off': 1, 'needs_adjudication': 1, 'rated_must_abstain': 1}
- 可提候選的格（依據）：{'T': 9, 'N': 4}
- 邊界格：['DR03:C', 'DR04:C', 'DR05:C', 'DR09:C', 'DR09:Me', 'DR11:C', 'DR13:C', 'DR13:M']
- 現有候選的偏差：{'DR01:M': 1, 'DR03:M': 2, 'DR04:M': 1, 'DR06:C': 1, 'DR08:Me': -1, 'DR09:M': 1, 'DR11:Me': 1, 'DR12:C': 1}
- 評分但規則要求棄權：['DR13:M']

- DR01：must_remain_abstained；{'C': 'eligible', 'M': 'calibrate', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR02：must_remain_abstained；{'C': 'eligible', 'M': 'conforms', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR03：must_remain_abstained；{'C': 'eligible', 'M': 'off', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR04：must_remain_abstained；{'C': 'eligible', 'M': 'calibrate', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR05：must_remain_abstained；{'C': 'abstain_required', 'M': 'abstain_required', 'Me': 'abstain_required'}；阻擋 ['C', 'M', 'Me']
- DR06：must_remain_abstained；{'C': 'calibrate', 'M': 'eligible', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR07：must_remain_abstained；{'C': 'conforms', 'M': 'eligible', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR08：fully_assessable；{'C': 'conforms', 'M': 'eligible', 'Me': 'calibrate'}；阻擋 []
- DR09：conditional_on_adjudication；{'C': 'eligible', 'M': 'calibrate', 'Me': 'needs_adjudication'}；阻擋 ['Me']
- DR10：must_remain_abstained；{'C': 'eligible', 'M': 'eligible', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR11：must_remain_abstained；{'C': 'eligible', 'M': 'abstain_required', 'Me': 'calibrate'}；阻擋 ['M']
- DR12：must_remain_abstained；{'C': 'calibrate', 'M': 'eligible', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR13：must_remain_abstained；{'C': 'eligible', 'M': 'rated_must_abstain', 'Me': 'abstain_required'}；阻擋 ['M', 'Me']
## D
- 格狀態：{'conforms': 17, 'off': 1, 'calibrate': 10, 'rated_must_abstain': 2, 'abstain_required': 6}
- 可提候選的格（依據）：{}
- 邊界格：['DR02:C', 'DR11:C']
- 現有候選的偏差：{'DR02:C': 2, 'DR03:M': 1, 'DR05:C': 1, 'DR05:M': -1, 'DR06:M': -1, 'DR07:M': -1, 'DR08:C': 1, 'DR09:M': -1, 'DR09:Me': 1, 'DR11:C': -1, 'DR11:Me': 1}
- 評分但規則要求棄權：['DR04:C', 'DR04:M']

- DR01：fully_assessable；{'C': 'conforms', 'M': 'conforms', 'Me': 'conforms'}；阻擋 []
- DR02：fully_assessable；{'C': 'off', 'M': 'conforms', 'Me': 'conforms'}；阻擋 []
- DR03：fully_assessable；{'C': 'conforms', 'M': 'calibrate', 'Me': 'conforms'}；阻擋 []
- DR04：must_remain_abstained；{'C': 'rated_must_abstain', 'M': 'rated_must_abstain', 'Me': 'abstain_required'}；阻擋 ['C', 'M', 'Me']
- DR05：must_remain_abstained；{'C': 'calibrate', 'M': 'calibrate', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR06：must_remain_abstained；{'C': 'conforms', 'M': 'calibrate', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR07：must_remain_abstained；{'C': 'conforms', 'M': 'calibrate', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR08：must_remain_abstained；{'C': 'calibrate', 'M': 'conforms', 'Me': 'abstain_required'}；阻擋 ['Me']
- DR09：fully_assessable；{'C': 'conforms', 'M': 'calibrate', 'Me': 'calibrate'}；阻擋 []
- DR10：fully_assessable；{'C': 'conforms', 'M': 'conforms', 'Me': 'conforms'}；阻擋 []
- DR11：fully_assessable；{'C': 'calibrate', 'M': 'conforms', 'Me': 'calibrate'}；阻擋 []
- DR12：must_remain_abstained；{'C': 'conforms', 'M': 'conforms', 'Me': 'abstain_required'}；阻擋 ['Me']

## 等價特徵群（跨案例）
- comprehensibility [0, False, False, False, False, True, False]：[['C', 'DR05', None], ['D', 'DR04', 4]]，差距 0
- comprehensibility [0, True, False, True, False, False, False]：[['C', 'DR01', None], ['C', 'DR02', None], ['C', 'DR03', None], ['C', 'DR04', None], ['D', 'DR02', 5], ['D', 'DR08', 4]]，差距 1
- comprehensibility [1, False, True, True, False, False, True]：[['C', 'DR06', 6], ['C', 'DR07', 5], ['C', 'DR08', 5], ['C', 'DR12', 6], ['D', 'DR05', 6], ['D', 'DR10', 5], ['D', 'DR12', 5]]，差距 1
- manageability [0, False, False, False, False, False, True, False]：[['C', 'DR05', None], ['C', 'DR11', None], ['C', 'DR13', 5], ['D', 'DR04', 6]]，差距 1
- manageability [0, False, True, False, False, False, False, False]：[['C', 'DR06', None], ['C', 'DR07', None], ['C', 'DR08', None], ['C', 'DR12', None], ['D', 'DR01', 3], ['D', 'DR05', 2], ['D', 'DR06', 2], ['D', 'DR07', 2], ['D', 'DR08', 3], ['D', 'DR09', 2]]，差距 1
- manageability [1, False, False, False, True, False, False, True]：[['C', 'DR01', 6], ['C', 'DR02', 5], ['D', 'DR10', 5]]，差距 1
- manageability [1, False, False, True, True, False, False, True]：[['C', 'DR03', 6], ['C', 'DR09', 5], ['D', 'DR12', 4]]，差距 2
- meaningfulness ['S', 'R', True, False]：[['C', 'DR08', 5], ['D', 'DR02', 6], ['D', 'DR10', 6]]，差距 1
- meaningfulness ['S', 'R', True, True]：[['C', 'DR11', 6], ['D', 'DR09', 6]]，差距 0
