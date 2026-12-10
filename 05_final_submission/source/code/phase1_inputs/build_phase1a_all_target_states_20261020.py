"""Input-only A8118 endpoint enrichment and descriptive profiles. No targets/API."""
from pathlib import Path
from copy import deepcopy
from collections import Counter,defaultdict
import json,hashlib
import pandas as pd
from target_household_state_v1 import snapshot,differences,integer
ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'outputs/phase1a_consumption12_cases_v1'
OUT=ROOT/'outputs/phase1_inputs/phase1a_all_target_states_20261020'
RAW=ROOT/'data/raw/klips_1_27차_stata'
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def classify(state):
 members=state['members'];ages=[m['age'] for m in members if m.get('age') is not None]
 stages=set();unknown=False
 for m in members:
  e=m['education_at_interview'];school=e['school_level'];progress=e['completion_status']
  if school=='미취학':stages.add('미취학')
  elif progress=='재학중':
   if school=='초등학교':stages.add('초등 재학')
   elif school in ['중학교','고등학교']:stages.add('중고등 재학')
   elif school in ['2년제 대학/전문대학','4년제 대학','대학원 석사','대학원 박사']:stages.add('대학 이상 재학')
   else:unknown=True
  if progress=='휴학중':stages.add('휴학 가구원 있음')
  if '미확인' in str(school) or (school not in ['미취학','무학'] and '미확인' in str(progress)):unknown=True
 if unknown:stages.add('교육상태 일부 미확인')
 if not any(s in stages for s in ['초등 재학','중고등 재학','대학 이상 재학']):
  stages.add('관측 재학생 없음(일부 미확인)' if unknown else '재학생 없음(관측상태 기준)')
 n=state['reported_household_size'];minor=any(a<18 for a in ages);senior=any(a>=65 for a in ages)
 group=('1인·65세 이상' if senior else '1인·65세 미만' if len(ages)==len(members) else '1인·나이 미확인') if n==1 else ('다인·미성년+고령' if minor and senior else '다인·미성년 있음' if minor else '다인·고령 있음' if senior else '다인·미성년/고령 관측 없음')
 return {'composition':group,'reported_size':n,'has_minor':minor,'has_senior':senior,'age_unknown':len(ages)!=len(members),'education_stages':sorted(stages),'cohabiting_roster_count':sum(m['residence']=='동거' for m in members),'roster_count':len(members),'employment_unknown_members':sum('미확인' in str(m.get('employment_status')) for m in members)}
def summary(rows):
 out={'records':len(rows),'families':len({r['family'] for r in rows})}
 for y in ['2022','2023']:
  cc=Counter();ee=Counter();qq=Counter();cross=Counter()
  for r in rows:
   c=r['classifications'][y];cc[c['composition']]+=1;ee.update(c['education_stages']);cross.update(c['composition']+' | '+s for s in c['education_stages'])
   qq['age_unknown_records']+=c['age_unknown'];qq['employment_unknown_records']+=c['employment_unknown_members']>0
   qq['cohabiting_count_differs_reported']+=c['cohabiting_roster_count']!=c['reported_size']
  out[y]={'composition':dict(cc),'education_overlapping':dict(ee),'composition_education_overlapping':dict(cross),'quality':dict(qq)}
 changes=Counter();transition=Counter();edtrans=Counter()
 for r in rows:
  changes.update(r['change_flags']);a,z=r['classifications']['2022'],r['classifications']['2023'];transition[a['composition']+' → '+z['composition']]+=1
  edtrans[' + '.join(a['education_stages'])+' → '+' + '.join(z['education_stages'])]+=1
 out['change_record_counts']=dict(changes);out['composition_transitions']=dict(transition);out['education_profile_transitions']=dict(edtrans)
 return out

def main():
 if OUT.exists():raise FileExistsError('Immutable output exists')
 maps=json.loads((ROOT/'data/reference/klips_profile_codes_2026_09_27.json').read_text())['maps'];ref=json.loads((ROOT/'data/reference/klips_input_labels_20261020.json').read_text())
 links={r['case_id']:r for r in read(SRC/'private/linkage_and_quality.jsonl')};sources={};hh={};pp={}
 for w in [25,26]:
  s=str(w);hp=RAW/f'klips{s}h.dta';p=RAW/f'klips{s}p.dta'
  with pd.read_stata(hp,iterator=True) as reader:labels=reader.variable_labels()
  nums={150,1406,1407}|{b+i for b in [220,260,360,380,420,660,680,700] for i in range(1,16)}
  cols=sorted(({f'hhid{s}',f'hwave{s}'}|{f'h{s}{n:04d}' for n in nums})&set(labels))
  assert not any(c.startswith(f'h{s}23') or c.startswith(f'h{s}25') for c in cols)
  df=pd.read_stata(hp,columns=cols,convert_categoricals=False);df=df[df[f'hwave{s}']==1];assert df[f'hhid{s}'].is_unique;hh[w]={int(r[f'hhid{s}']):r for r in df.to_dict('records')}
  with pd.read_stata(p,iterator=True) as reader:labels=reader.variable_labels()
  pc=[c for c in ['pid',f'hhid{s}']+[f'p{s}{n}' for n in ['0201','0211','0314','0350','0351','0352','9501','9502']] if c in labels]
  df=pd.read_stata(p,columns=pc,convert_categoricals=False);assert df.pid.is_unique;pp[w]={int(r['pid']):r for r in df.to_dict('records')}
  for path,cs in [(hp,cols),(p,pc)]:sources[str(path.relative_to(ROOT))]={'sha256':sha(path),'columns':cs}
  print('Loaded wave',w,flush=True)
 OUT.mkdir();allrows=[];failure=[];unknown=Counter();verified=Counter()
 for role in ['training','development','evaluation']:
  src=SRC/role/'inputs.jsonl';sources[str(src.relative_to(ROOT))]={'sha256':sha(src)};dest=OUT/role;dest.mkdir()
  with (dest/'enriched_inputs.jsonl').open('w') as outf,(dest/'state_linkage_private.jsonl').open('w') as lf:
   for r in read(src):
    cid=r['case_id'];link=links[cid];mapping={m['pid']:m['member_index'] for m in link['member_links']};states={};priv={}
    missing=[w for w in [25,26] if int(link['source_households'][str(w)]) not in hh[w]]
    if missing:failure.append({'case_id':cid,'role':role,'missing_waves':missing});continue
    for w in [25,26]:
     hid=int(link['source_households'][str(w)]);state,ml=snapshot(hh[w][hid],w,pp[w],mapping,maps,ref)
     for m in state['members']:
      if w==25:m['education_at_interview']['observation_timing']='기준연도 가구 조사에서 보고된 상태; 정확한 상태 변화일은 미확인'
      for k in ['occupation','employment_type','employment_position']:
       if '확인 필요' in str(m.get(k)):unknown[k]+=1
     states[str(w+1997)]=state;priv[str(w+1997)]=ml
    a,z=states['2022'],states['2023'];diff=differences(a,z);hidchange=link['source_households']['25']!=link['source_households']['26']
    original=r['model_input'];x=deepcopy(original)
    # Only add baseline education to the original state, keeping other old fields intact.
    baseline={m['member_index']:m for m in a['members']}
    assert set(baseline)=={m['member_index'] for m in x['household_at_2022_interview']['members']}
    for m in x['household_at_2022_interview']['members']:m['education_at_interview']=deepcopy(baseline[m['member_index']]['education_at_interview'])
    block={'평가연도':2023,'관측상태':z,'기준과의 관측 차이':diff,'기준가구와 가구번호 변경':hidchange,'가구조사 정확한 날짜':'미확인','정보 성격':'평가연도 조사 시점의 관측 상태; 변화일과 연중 유지기간은 미확인'}
    x['목표연도 가구상태']=[block]
    restored=deepcopy(x);del restored['목표연도 가구상태']
    for m in restored['household_at_2022_interview']['members']:del m['education_at_interview']
    assert restored==original;verified['source_preservation']+=1
    assert all('assets' not in s and 'consumption' not in s for s in states.values())
    assert '"pid"' not in json.dumps(block);verified['target_info_boundary']+=1
    # Stable PID/member correspondence across both endpoints.
    reverse={}
    for ms in priv.values():
     for m in ms:
      if m['member_index'] in reverse:assert reverse[m['member_index']]==m['pid']
      reverse[m['member_index']]=m['pid']
    verified['stable_member_link']+=1
    flags=[];changes=diff['관측값 차이'];paths=[d['항목'] for d in changes]
    for name,condition in [('household_size', 'reported_household_size' in paths),('roster_members', bool(diff['기준명부에만 있는 가구원번호'] or diff['목표명부에만 있는 가구원번호'])),('housing_tenure','housing_tenure' in paths),('housing_type','housing_type' in paths),('education_school_or_status',any('/education/school_level' in k or '/education/completion_status' in k for k in paths)),('education_grade',any('/education/reported_grade' in k for k in paths)),('employment_status',any(k.endswith('/employment_status') for k in paths)),('employment_type_or_position',any(k.endswith('/employment_type') or k.endswith('/employment_position') for k in paths)),('occupation',any(k.endswith('/occupation') for k in paths)),('residence',any(k.endswith('/residence') for k in paths)),('unknown_observation_difference',bool(diff['확인 불가 차이'])),('household_id_changed',hidchange)]:
     if condition:flags.append(name)
    if flags:flags.append('any_listed_change_or_uncertainty')
    item={'case_id':cid,'family':link['family'],'role':role,'classifications':{y:classify(s) for y,s in states.items()},'change_flags':flags,'states':states,'differences':diff,'private_member_links':priv}
    allrows.append(item);outf.write(json.dumps({'case_id':cid,'model_input':x},ensure_ascii=False,allow_nan=False)+'\n');lf.write(json.dumps(item,ensure_ascii=False,allow_nan=False)+'\n')
  print('Finished',role,flush=True)
 assert len(allrows)+len(failure)==8118
 # Existing v6 development target blocks must match this independent full-cohort build.
 existing=ROOT/'outputs/phase1_inputs/household_decision_v6_target_state_20261020/1a/korean_inputs.jsonl'
 current={(r['case_id']['case_id'] if isinstance(r['case_id'],dict) else r['case_id']):r['model_input']['목표연도 가구상태'][0]['관측상태'] for r in read(existing)}
 for r in allrows:
  if r['case_id'] in current:
   assert r['states']['2023']==current[r['case_id']];verified['existing_v6_development_target_match']+=1
 save(OUT/'link_failures_private.json',failure)
 report={'status':'COMPLETE_INPUT_ONLY_ENRICHMENT','attempted_records':8118,'linked_records':len(allrows),'unlinked_records':len(failure),'profiles':{'all':summary(allrows),**{role:summary([r for r in allrows if r['role']==role]) for role in ['training','development','evaluation']}},'verification':dict(verified),'unknown_label_member_observations':dict(unknown),'sources':sources,'llm_calls':0,'target_consumption_files_read':False,'limitations':['Record counts, no survey weights. Related households are not independent families.','Education categories overlap; roster includes noncohabiting members. Cohabiting count retained separately.','No observed student is not no education spending. Leave of absence separate.','Endpoint state differences, not dated transitions or causal events.','Old input bundle enriched; not a full migration to latest personal-earnings/prompt contract. No requests generated.','Partial missingness retained; no reallocation or automatic exclusion.']}
 save(OUT/'summary.json',report);save(ROOT/'docs/evidence/phase1a_all_target_states_2026_10_20.json',report)
 save(OUT/'manifest.json',{'sources':sources,'files':{str(p.relative_to(OUT)):sha(p) for p in OUT.rglob('*') if p.is_file()},'code_sha256':sha(Path(__file__))})
 for n,v in sources.items():assert sha(ROOT/n)==v['sha256']
 print(json.dumps({k:report[k] for k in ['status','linked_records','unlinked_records','verification','unknown_label_member_observations']},ensure_ascii=False))
if __name__=='__main__':main()
