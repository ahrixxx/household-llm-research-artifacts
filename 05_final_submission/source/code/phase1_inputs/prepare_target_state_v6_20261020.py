"""Build immutable A/B target-state enriched requests, offline only."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
import json,hashlib,shutil
import pandas as pd
from target_household_state_v1 import snapshot,differences,features,integer
from household_decision_v2 import messages,facts,synthetic,parse,years
ROOT=Path(__file__).resolve().parents[2];RAW=ROOT/'data/raw/klips_1_27차_stata'
SOURCE=ROOT/'outputs/phase1_inputs/household_decision_v5_20261020';OUT=ROOT/'outputs/phase1_inputs/household_decision_v6_target_state_20261020'
def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def lines(p,rows):p.write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in rows))
def main():
 if OUT.exists():raise FileExistsError('Immutable bundle')
 manifest=json.loads((SOURCE/'manifest.json').read_text())
 for n,h in manifest['files'].items():assert sha(SOURCE/n)==h
 maps=json.loads((ROOT/'data/reference/klips_profile_codes_2026_09_27.json').read_text())['maps'];reference=json.loads((ROOT/'data/reference/klips_input_labels_20261020.json').read_text())
 inputs={t:read(SOURCE/t/'korean_inputs.jsonl') for t in ['1a','1b']}
 links={'1b':{r['case_id']:r for r in read(SOURCE/'1b/private_linkage.jsonl')}}
 ids={r['case_id']['case_id'] if isinstance(r['case_id'],dict) else r['case_id'] for r in inputs['1a']}
 links['1a']={r['case_id']:r for r in read(ROOT/'outputs/phase1a_consumption12_cases_v2_member_earnings/private/linkage_and_quality.jsonl') if r['case_id'] in ids}
 waves=sorted({yr-1997 for rs in inputs.values() for r in rs for yr in years(r['model_input'])});hh={};people={};sources={};unknown=Counter()
 for w in waves:
  s=f'{w:02}';hp=RAW/f'klips{s}h.dta';pp=RAW/f'klips{s}p.dta'
  with pd.read_stata(hp,iterator=True) as rd:labels=rd.variable_labels()
  nums={150,1406,1407}|{b+i for b in [220,260,360,380,420,660,680,700] for i in range(1,16)}
  hc=sorted(({f'hhid{s}',f'hwave{s}'}|{f'h{s}{n:04d}' for n in nums})&set(labels))
  assert not any(c.startswith(f'h{s}23') or c.startswith(f'h{s}25') for c in hc)
  h=pd.read_stata(hp,columns=hc,convert_categoricals=False);h=h[h[f'hwave{s}']==1];assert h[f'hhid{s}'].is_unique;hh[w]={int(r[f'hhid{s}']):r for r in h.to_dict('records')}
  with pd.read_stata(pp,iterator=True) as rd:pl=rd.variable_labels()
  pc=[c for c in ['pid',f'hhid{s}']+[f'p{s}{n}' for n in ['0201','0211','0314','0350','0351','0352','9501','9502']] if c in pl]
  p=pd.read_stata(pp,columns=pc,convert_categoricals=False);assert p.pid.is_unique;people[w]={int(r['pid']):r for r in p.to_dict('records')}
  sources[str(hp)]={'sha256':sha(hp),'columns':hc};sources[str(pp)]={'sha256':sha(pp),'columns':pc}
 OUT.mkdir();summary={};private=[]
 for task,rs in inputs.items():
  dest=OUT/task;dest.mkdir();xs=[];req=[];keys=[];fs=[];items=0;changed=0
  for r in rs:
   cid=r['case_id'];lookup=cid['case_id'] if isinstance(cid,dict) else cid;l=links[task][lookup];original=r['model_input'];x=deepcopy(original)
   before=x['household_before_event'] if task=='1b' else x['household_at_2022_interview']
   ml=l['state_audit']['member_links'] if task=='1b' else l['member_links'];mapping={q['pid']:q['member_index'] for q in ml}
   basew=before['interview_year']-1997;basehid=l['source_households'][str(basew)];blocks=[]
   for yr in years(x):
    w=yr-1997
    hid=integer(people[w][l['pid']].get(f'hhid{w:02}'),1) if task=='1b' else int(l['source_households'][str(w)])
    state,memberlinks=snapshot(hh[w][hid],w,people[w],mapping,maps,reference)
    diff=differences(before,state);flag=hid!=basehid;changed+=flag
    block={'평가연도':yr,'관측상태':state,'기준과의 관측 차이':diff,'기준가구와 가구번호 변경':flag,'가구조사 정확한 날짜':'미확인','정보 성격':'평가연도 조사 시점의 관측 상태; 변화일과 연중 유지기간은 미확인'};blocks.append(block)
    fs.append({'case_id':cid,'target_year':yr,'features':features(block)})
    private.append({'task':task,'case_id':cid,'target_year':yr,'wave':w,'hid':hid,'member_links':memberlinks})
    for m in state['members']:
     for k in ['occupation','employment_type','employment_position']:
      if isinstance(m.get(k),str) and '확인 필요' in m[k]:unknown[k]+=1
   x['목표연도 가구상태']=blocks
   restored=deepcopy(x);del restored['목표연도 가구상태'];assert restored==original
   ms=messages(x);pred=parse(json.dumps(synthetic(x),ensure_ascii=False),x)
   assert all(pred['facts_match'].values()) and not pred['reference_errors'] and not pred['judgment_structure_errors']
   assert all(all(v for k,v in c.items() if k not in ['year','item']) for c in pred['direction_amount_checks']);items+=len(pred['direction_amount_checks'])
   serialized=json.dumps(blocks,ensure_ascii=False)
   assert '"pid"' not in serialized and '"assets"' not in serialized and '"consumption"' not in serialized and '"code"' not in serialized
   xs.append({'case_id':cid,'model_input':x});req.append({'case_id':cid,'messages':ms});keys.append({'case_id':cid,'expected_facts':facts(x)})
  for name,data in [('korean_inputs',xs),('requests',req),('fact_grading_keys',keys),('statistical_features_unfitted',fs)]:lines(dest/(name+'.jsonl'),data)
  for name in ['targets.jsonl','private_linkage.jsonl','excluded_case_ids_private.json']:
   if (SOURCE/task/name).exists():shutil.copyfile(SOURCE/task/name,dest/name);assert sha(SOURCE/task/name)==sha(dest/name)
  summary[task]={'requests':len(req),'target_records':len(fs),'item_checks':items,'fact_fields':len(facts(xs[0]['model_input'])),'household_id_changed_records':changed}
 lines(OUT/'target_state_linkage_private.jsonl',private)
 for n,h in manifest['files'].items():assert sha(SOURCE/n)==h
 report={'status':'PREPARED_OFFLINE_NO_API','tasks':summary,'unknown_labels':dict(unknown),'api_calls':0,'source_manifest':sha(SOURCE/'manifest.json'),'raw_sources':sources,'baseline_status':'Feature sidecars for prepared A/B cases only; no training enrichment, encoding, fitting or baseline performance claims.','limitations':['Snapshots, not dated events.','Different household IDs flagged, not excluded.','No new consumption/asset columns read.','Personal interview dates not household interview dates.','Unresolved labels preserved as unknown.','Full family split, primary weighting, repeats, and baseline training still pending.'],'files':{str(p.relative_to(OUT)):sha(p) for p in OUT.rglob('*') if p.is_file()}}
 for p in [OUT/'manifest.json',ROOT/'docs/evidence/household_decision_v6_target_state_2026_10_20.json']:p.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'tasks':summary,'unknown_labels':dict(unknown),'api_calls':0},ensure_ascii=False))
if __name__=='__main__':main()
