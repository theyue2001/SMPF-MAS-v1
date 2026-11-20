#!/usr/bin/env python3
"""Deterministic mapping of six-field intake into eight-module *skeleton*.
Does not read media, extract evidence, de-identify, or call an LLM.
"""
from pathlib import Path
import json
import sys

def normalize_six_sections(intake: dict, confirmed_evidence: list | None = None) -> dict:
    permitted = intake.get('authorization') or {}
    # Evidence candidates, if supplied, must have separately confirmed authorization.
    evidence = []
    for e in confirmed_evidence or []:
        if (e.get('consent_status') == 'approved_for_processing'
            and e.get('evidence_id') and e.get('source_id') and e.get('source_locator')):
            evidence.append(dict(e))
    prelim = intake.get('preliminary_findings') or {}
    return {
        'case_id': intake.get('case_id'),
        'bundle_version':'v0.9-unreviewed-structural-skeleton',
        'background_scope':{
            'topic':(intake.get('research_background') or {}).get('topic'),
            'design_target':(intake.get('research_background') or {}).get('design_target'),
            'purpose':(intake.get('research_background') or {}).get('purpose'),
            'research_questions':(intake.get('research_background') or {}).get('research_questions',[]),
            'main_tasks':[ctx.get('task') for ctx in intake.get('use_contexts',[]) if ctx.get('task')],
        },
        'users_samples':{
            'population':(intake.get('target_users') or {}).get('population'),
            'reported_participant_count':(intake.get('target_users') or {}).get('participant_count'),
            'participants':[],
            'note':'Anonymous participant IDs must be supplied from verified actual user records; do not infer from reported count.'
        },
        'methods_sources':{
            'methods':intake.get('research_methods',[]),
            'sources':[{'source_id':a.get('source_id'), 'source_type':a.get('source_type'),
                        'consent_status':a.get('consent_status'),
                        'processing_status':a.get('processing_status'),
                        'source_locator':a.get('source_locator')}
                       for a in intake.get('attachments',[])]
        },
        'original_evidence':evidence,
        'contexts_behaviors':intake.get('use_contexts',[]),
        'pain_points_need_clues':prelim.get('need_clues',[]),
        'need_importance':{'records':prelim.get('need_importance_records',[]),
                           'assessment_protocol':prelim.get('importance_assessment_protocol')},
        'integrity_authorization':{
            k:permitted.get(k,False) for k in
            ('deidentified','research_use_approved','external_ai_processing_approved')},
        'quality_review':{},
        'review_status':'not_reviewed'
    }

if __name__=='__main__':
    if len(sys.argv)!=2: raise SystemExit('Usage: python normalize_intake.py six_section_intake.json')
    inp=json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))
    print(json.dumps(normalize_six_sections(inp),ensure_ascii=False,indent=2))
