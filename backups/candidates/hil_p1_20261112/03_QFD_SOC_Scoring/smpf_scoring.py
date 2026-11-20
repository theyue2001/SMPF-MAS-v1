"""SMPF–MAS deterministic reference calculator, v0.7 (2026-11-07).
Source: peer review修正版本拷貝(10).docx, accepted tracked changes, §3.4.
Does NOT call LLM. No real participant data. Historical Group 1 formulas are not used.
"""
import math

VALID_RELATIONSHIPS = (0, 1, 3, 5, 7, 9)
SOC_DIMS = ('comprehensibility','manageability','meaningfulness')

def validate_number(v, name):
    if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v):
        raise ValueError(f'{name}: missing / invalid value (not zero)')
    return float(v)

def validate_weights(ws, keys):
    if set(ws) != set(keys):
        raise ValueError(f'weights keys must be {list(keys)}')
    w = [validate_number(ws[k], k) for k in keys]
    if any(x<0 or x>1 for x in w) or not math.isclose(sum(w),1.0,abs_tol=1e-9):
        raise ValueError('weights must be within 0–1 and sum to 1')
    return w

def qfd_importance(needs, requirement_ids, relations):
    """needs: dict need_id->importance (1..5); relations: dict (need_id,requirement_id)->0/1/3/5/7/9."""
    if not needs or not requirement_ids or len(set(requirement_ids)) != len(requirement_ids):
        raise ValueError('need nonempty needs and unique active requirements')
    for nid, k in needs.items():
        k=validate_number(k,f'importance {nid}')
        if int(k)!=k or not 1<=k<=5: raise ValueError('importance must be integer 1–5')
    required={(nid,rid) for nid in needs for rid in requirement_ids}
    if set(relations)!=required:
        raise ValueError('missing or unknown relation; missing is not 0')
    for key,v in relations.items():
        if validate_number(v,str(key)) not in VALID_RELATIONSHIPS:
            raise ValueError('new MAS relation must be 0/1/3/5/7/9')
    return {rid:sum(needs[nid]*relations[(nid,rid)] for nid in needs) for rid in requirement_ids}

def minmax_qfd(h):
    """Only pass active evaluated requirements in same case. Empty columns excluded upstream."""
    if not h: raise ValueError('no active evaluated design requirements')
    h={k:validate_number(v,f'QFD {k}') for k,v in h.items()}
    if any(v<0 for v in h.values()): raise ValueError('QFD score cannot be negative')
    lo,hi=min(h.values()),max(h.values())
    if math.isclose(hi,lo,abs_tol=1e-12):
        raise ValueError('min = max; normalization undefined, requires review')
    return {rid:(v-lo)/(hi-lo) for rid,v in h.items()}

def soc_weighted(ratings,weights):
    w=validate_weights(weights,SOC_DIMS)
    result={}
    for rid, dims in ratings.items():
        if set(dims)!=set(SOC_DIMS): raise ValueError('missing/extra SOC dimension')
        norms=[]
        for d in SOC_DIMS:
            v=validate_number(dims[d],f'{rid}.{d}')
            if int(v)!=v or not 1<=v<=7: raise ValueError('SOC ratings must be integers 1–7')
            norms.append((v-1)/6)
        result[rid]=sum(a*b for a,b in zip(norms,w))
    return result

def _ranks(rows, key):
    """Competition ranks (1,1,3 for ties), preserve ties as substantive equals."""
    sorted_rows=sorted(rows,key=lambda r:(-r[key],r['requirement_id']))
    last=None; last_rank=0; ranks={}
    for pos,row in enumerate(sorted_rows,1):
        value=row[key]
        if last is None or not math.isclose(value,last,rel_tol=1e-12,abs_tol=1e-12):
            last_rank=pos
        ranks[row['requirement_id']]=last_rank
        last=value
    return ranks

def integrate(qfd_norm, soc, weights):
    """Compute QFD-only, multiplicative and additive rankings; do NOT choose final method."""
    if set(qfd_norm)!=set(soc): raise ValueError('QFD/SOC requirement IDs mismatch')
    alpha,beta=validate_weights(weights,('alpha','beta'))
    rows=[]
    for rid in qfd_norm:
        q=validate_number(qfd_norm[rid],f'qfd {rid}')
        v=validate_number(soc[rid],f'soc {rid}')
        if q<0 or q>1 or v<0 or v>1: raise ValueError('normalized scores must be 0–1')
        rows.append({'requirement_id':rid,'qfd_normalized':q,'soc_weighted':v,
                     'step12_multiplicative_joint_strength':q*v,
                     'step13_weighted_additive_score':alpha*q+beta*v})
    for field,dest in [
        ('qfd_normalized','qfd_only_rank'),
        ('step12_multiplicative_joint_strength','multiplicative_rank'),
        ('step13_weighted_additive_score','weighted_additive_rank')]:
        ranked=_ranks(rows,field)
        for row in rows: row[dest]=ranked[row['requirement_id']]
    return sorted(rows,key=lambda r:r['requirement_id'])

def select_final_order(rows, method, decision):
    """Only a documented human-team decision can select an ordering."""
    mapping={'multiplicative_step12':'step12_multiplicative_joint_strength',
             'weighted_additive_step13':'step13_weighted_additive_score'}
    if method not in mapping: raise ValueError('method must be explicitly selected by design team')
    if not isinstance(decision,dict) or not all(decision.get(k) for k in
                   ('decision_id','approved_by_role','reason','method_version')):
        raise ValueError('human decision metadata incomplete')
    return sorted(rows,key=lambda r:(-r[mapping[method]],r['requirement_id']))
