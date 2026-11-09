"""Run two synthetic engineering cases using a deterministic calculator. No external API."""
import json, sys
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/'03_QFD_SOC_Scoring'))
from smpf_scoring import qfd_importance,minmax_qfd,soc_weighted,integrate

def run(folder):
    cfg=json.loads((folder/'run_config.json').read_text(encoding='utf-8'))
    needs=json.loads((folder/'structured_needs.json').read_text(encoding='utf-8'))
    reqs=json.loads((folder/'qfd_requirements.json').read_text(encoding='utf-8'))
    soc=json.loads((folder/'soc_assessments.json').read_text(encoding='utf-8'))
    ns={n['need_id']:n['importance'] for n in needs}
    ids=[r['requirement_id'] for r in reqs]
    rr={(r['need_id'],dr['requirement_id']):r['strength'] for dr in reqs for r in dr['relations']}
    h=qfd_importance(ns,ids,rr)
    q=minmax_qfd(h)
    s=soc_weighted({r['requirement_id']:r['ratings'] for r in soc},cfg['soc_weights'])
    out=integrate(q,s,cfg['integration_weights'])
    return {'case_id':cfg['case_id'],'synthetic':True,'qfd_raw':h,'qfd_normalized':q,'soc_weighted':s,
            'final_method_selected':None,'all_requirement_scores_and_ranks':out}

if __name__=='__main__':
    for p in sorted(BASE.glob('synthetic_*/')):
        res=run(p)
        target=p/'expected_calculation_output.json'
        target.write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(res['case_id'],'->',str(target),'rank:',[x['requirement_id'] for x in res['all_requirement_scores_and_ranks']])
