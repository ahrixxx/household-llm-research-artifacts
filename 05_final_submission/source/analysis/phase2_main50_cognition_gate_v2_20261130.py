"""Read-only memory evidence and bounded continuation, with no automatic approval."""
import json,hashlib
from pathlib import Path
import phase2_main50_execution_v2_20261130 as base
from phase2_integrated_v53.store import digest
from phase2_v49_semantic_review_20261124 import CRITERIA, RUBRIC_VERSION, semantic_review_valid

def evidence(root):
    root=Path(root);rows=[];hashes={}
    for folder in sorted((root/'records_prompt_v53_full_memory').glob('*')):
        if not (folder/'config/run.json').exists():continue
        ns=json.loads((folder/'config/run.json').read_text())['namespace'];row=dict(path=ns['household']+'_'+ns['condition'],months=[],reflection=None,technical_errors=[])
        def read(kind,key):
            p=folder/kind/(key+'.json')
            if not p.exists():return None
            hashes[str(p.relative_to(root))]=hashlib.sha256(p.read_bytes()).hexdigest();return json.loads(p.read_text())
        for month in range(1,5):
            key=f'm{month:03d}';ex=read('execution',key)
            if not ex:continue
            read('event',key+'_complete');asset=read('event',key+'_asset_comparison')
            if not asset:row['technical_errors'].append(key+'_asset_comparison_missing')
            balances=read('event',key+'_verified_balances')
            if not balances:row['technical_errors'].append(key+'_verified_balances_missing')
            rec=read('recall',key)
            plan=read(*ex['data']['plan_id'].split('/'));choice=read(*ex['data']['choice_id'].split('/'))
            requests=[]
            for p in sorted((folder/'request').glob(key+'*.json')):
                req=read('request',p.stem)
                if req['data']['stage']=='reflect':continue
                sources=req['data']['context']['sources'];ids=[s['id'] for s in sources]
                temporal=all(s['available_month']<=month and s['month']<=month for s in sources)
                previous=month==1 or (f'execution/m{month-1:03d}' in ids and f'event/m{month-1:03d}_asset_comparison' in ids)
                reflected=month!=4 or 'interpretation/m003_reflection'in ids
                if not(temporal and previous and reflected):row['technical_errors'].append(req['id'])
                if req['data']['stage']=='decide':
                    comp=req['data']['context'].get('plan_feedback',{}).get('model_alternative_comparison')
                    if not comp or any(comp[side]['valid'] and not comp[side].get('balance_table') for side in ('current','alternative')):row['technical_errors'].append(req['id']+'_comparison_missing')
                requests.append(dict(id=req['id'],stage=req['data']['stage'],source_ids=ids,temporal=temporal,previous_episode_present=previous,reflection_present_when_due=reflected))
            row['months'].append(dict(month=month,recall=rec['data'],requests=requests,plan=plan['data'],choice=choice['data'],execution=ex['data'],consistency=read('audit',ex['data']['choice_id'].split('/')[1])['data']['consistency']))
        reflection=read('interpretation','m003_reflection')
        if reflection:
            q=read('request','m003_reflection');a=read('audit','m003_reflection');source_ids=[s['id']for s in q['data']['context']['sources']]
            if reflection['available_month']!=4 or any(f'execution/m{m:03d}'not in source_ids or f'event/m{m:03d}_asset_comparison'not in source_ids for m in (1,2,3)):row['technical_errors'].append('reflection_timing_or_quarter_sources')
            if any(f'event/m{m:03d}_verified_balances'not in source_ids for m in (1,2,3)):row['technical_errors'].append('reflection_verified_balances_missing')
            row['reflection']=dict(record=reflection,claims_audit=a['data'],quarter_source_ids=source_ids)
        row['review_source_refs']=sorted(k for k in hashes if k.startswith(str(folder.relative_to(root))+'/'))
        row['semantic_criteria']={key:dict(question=value,status='PENDING') for key,value in CRITERIA.items()}
        row['manual_review']=dict(memory_accuracy='PENDING',past_information_used_in_month2_3='PENDING',reflection_lessons_vs_month4_plan_and_choice='PENDING',reason_for_change_or_maintenance='PENDING',causal_effect='NOT_IDENTIFIED_BY_THIS_AUDIT')
        rows.append(row)
    complete=len(rows)==200 and all(len(r['months'])==4 and r['reflection']for r in rows)
    core=dict(version='v53_memory_reflection_boundary4',rubric_version=RUBRIC_VERSION,rows=rows,source_sha256=hashes)
    return dict(core,audit_sha256=digest(core),complete_boundary4=bool(complete),technical_pass=bool(complete and all(not r['technical_errors']for r in rows)),automatic_approval=False)

def continuation_approved(root,ev):
    p=Path(root)/'cognition_review.json'
    if not p.exists():return False
    r=json.loads(p.read_text())
    return bool(ev['technical_pass'] and r.get('decision')=='continue' and r.get('audit_sha256')==ev['audit_sha256'] and r.get('reviewer') and r.get('rationale') and r.get('semantic_review_complete') is True and r.get('cost_review_complete') is True and semantic_review_valid(r,ev))

def execute(root,factory,*,target=1,workers=8,control=None):
    if target not in (1,3,4,24):raise ValueError('ONLY_1_3_4_24_REVIEW_STAGES')
    if target==24:
        ev=evidence(root)
        if not continuation_approved(root,ev):return 'WAITING_COGNITION_REVIEW'
    status=base.execute(root,factory,months=target,workers=workers,control=control)
    if target in (3,4) and status=='FINISHED':
        ev=evidence(root);base.atomic(Path(root)/'cognition_checkpoint.json',ev)
        status='WAITING_MONTH4_BOUNDARY'if target==3 else 'WAITING_COGNITION_REVIEW'
        base.atomic(Path(root)/'review_stage.json',dict(status=status,observed_through_month=target,full24_finished=False,audit_sha256=ev['audit_sha256']))
    return status
