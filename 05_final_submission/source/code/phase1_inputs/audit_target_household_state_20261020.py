"""Input-only target-year state availability/change audit; no consumption columns/API."""
from pathlib import Path
import json,hashlib
from collections import Counter
import pandas as pd
ROOT=Path(__file__).resolve().parents[2];RAW=ROOT/'data/raw/klips_1_27차_stata'
def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def valid(v):
 try:return int(v) if pd.notna(v) and v>=0 else None
 except (ValueError,TypeError):return None
def main():
 b=ROOT/'outputs/phase1_inputs/fullpool_wage_korean_v4_direction_amount_20261020'
 xs={r['case_id']:r['model_input'] for r in read(b/'korean_inputs.jsonl')};cases=[]
 for l in read(b/'private_linkage.jsonl'):
  x=xs[l['case_id']]
  for yr in x['target_years']:cases.append(dict(task='1b',cid=l['case_id'],pid=l['pid'],base=x['event_year']-1,year=yr))
 a=ROOT/'outputs/phase1a_consumption12_cases_v2_member_earnings'
 ax=read(a/'development/inputs.jsonl');ids={r['case_id'] for r in ax}
 for l in read(a/'private/linkage_and_quality.jsonl'):
  if l['case_id'] not in ids:continue
  cases.append(dict(task='1a',cid=l['case_id'],base=2022,year=2023,hids={int(k):v for k,v in l['source_households'].items()}))
 waves=sorted({q[y]-1997 for q in cases for y in ['base','year']});hh={};pp={};labels={};sources={}
 for w in waves:
  s=f'{w:02}';hp=RAW/f'klips{s}h.dta';p=RAW/f'klips{s}p.dta'
  with pd.read_stata(hp,iterator=True) as r:hl=r.variable_labels()
  nums={150,1401,1406,1407}|{base+i for base in [220,260,360,380,420,500,520,560,580,660,680,700] for i in range(1,16)}
  hc=sorted(({f'hhid{s}',f'hwave{s}'}|{f'h{s}{n:04}' for n in nums})&set(hl))
  df=pd.read_stata(hp,columns=hc,convert_categoricals=False);df=df[df[f'hwave{s}']==1];assert df[f'hhid{s}'].is_unique
  hh[w]={int(r[f'hhid{s}']):r for r in df.to_dict('records')}
  with pd.read_stata(p,iterator=True) as r:pl=r.variable_labels()
  pc=[c for c in ['pid',f'hhid{s}']+[f'p{s}{n}' for n in ['0201','0211','0314','0350','0351','0352','9501','9502']] if c in pl]
  df=pd.read_stata(p,columns=pc,convert_categoricals=False);pp[w]={int(r['pid']):r for r in df.to_dict('records')}
  labels[str(w)]={c:hl[c] for c in hc};sources[str(hp)]={'columns':hc};sources[str(p)]={'columns':pc}
 def state(q,year):
  w=year-1997;s=f'{w:02}'
  hid=q.get('hids',{}).get(w) if q['task']=='1a' else valid(pp[w].get(q['pid'],{}).get(f'hhid{s}'))
  r=hh[w].get(hid)
  if r is None:return None
  members={}
  for i in range(1,16):
   pid=valid(r.get(f'h{s}{220+i:04}'))
   if not pid or valid(r.get(f'h{s}{380+i:04}')) in [3,4] or valid(r.get(f'h{s}{420+i:04}')) in [3,4]:continue
   p=pp[w].get(pid,{})
   if valid(p.get(f'hhid{s}'))!=hid:p={}
   members[pid]={'school':valid(r.get(f'h{s}{660+i:04}')),'progress':valid(r.get(f'h{s}{680+i:04}')),'grade':valid(r.get(f'h{s}{700+i:04}')),'employment':valid(p.get(f'p{s}0201')),'type':valid(p.get(f'p{s}0211')),'position':valid(p.get(f'p{s}0314')),'date':all(valid(p.get(f'p{s}{n}')) not in (None,0) for n in ['9501','9502'])}
  return {'hid':hid,'size':valid(r.get(f'h{s}0150')),'tenure':valid(r.get(f'h{s}1406')),'housing':valid(r.get(f'h{s}1407')),'members':members,'move':valid(r.get(f'h{s}1401'))}
 counts={t:Counter() for t in ['1a','1b']};private=[]
 for q in cases:
  c=counts[q['task']];c['target_records']+=1;a0=state(q,q['base']);z=state(q,q['year'])
  if not z:c['target_state_missing']+=1;continue
  c['target_state_linked']+=1;c['target_members']+=len(z['members'])
  for m in z['members'].values():
   c['school_observed_members']+=m['school'] is not None;c['progress_observed_members']+=m['progress'] is not None;c['employment_observed_members']+=m['employment'] in [1,2];c['personal_interview_date_members']+=m['date']
  if not a0:c['baseline_missing']+=1;continue
  flags={}
  for k in ['size','tenure','housing']:
   ok=a0[k] is not None and z[k] is not None;c[k+'_comparable']+=ok;flags[k+'_changed']=ok and a0[k]!=z[k]
  flags['roster_changed']=set(a0['members'])!=set(z['members'])
  flags['household_id_changed']=a0['hid']!=z['hid']
  common=set(a0['members'])&set(z['members']);flags['education_changed']=False;flags['employment_changed']=False;flags['other_member_employment_changed']=False;flags['employment_type_or_position_changed']=False
  for pid in common:
   ma,mz=a0['members'][pid],z['members'][pid]
   for k in ['school','progress']:
    if ma[k] is not None and mz[k] is not None and ma[k]!=mz[k]:flags['education_changed']=True
   if ma['employment'] in [1,2] and mz['employment'] in [1,2] and ma['employment']!=mz['employment']:
    flags['employment_changed']=True
    if q['task']=='1b' and pid!=q['pid']:flags['other_member_employment_changed']=True
   if ma['employment']==mz['employment']==1:
    for k in ['type','position']:
     if ma[k] is not None and mz[k] is not None and ma[k]!=mz[k]:flags['employment_type_or_position_changed']=True
  for k,v in flags.items():c[k]+=v
  c['any_profile_change_excluding_id']+=any(v for k,v in flags.items() if k!='household_id_changed')
  private.append({**q,'flags':flags})
 out=ROOT/'outputs/phase1_inputs/target_state_audit_20261020';out.mkdir(exist_ok=True)
 (out/'changes_private.jsonl').write_text(''.join(json.dumps(q)+'\n' for q in private))
 report={'status':'INPUT_ONLY_AUDIT_NO_PROMPT_CHANGE_NO_API','counts':{k:dict(v) for k,v in counts.items()},'sources':sources,'timing':'State in target year uses wave=year-1997. Annual target consumption/income uses next survey wave=year-1996.','limitations':['Roster differences are observed roster differences, not confirmed births/deaths/moves.','Education changes are school/progress changes among linked persistent members, not exact transition dates.','B counts are event-target records, not independent families; overlaps repeat members.','Employment missing includes children and nonrespondents; do not equate with unemployment.','Historical numeric-code comparisons; codebook harmonization required before production.','Target assets and target consumption were not read.']}
 (ROOT/'docs/evidence/target_household_state_audit_2026_10_20.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(report['counts'],ensure_ascii=False,indent=2))
if __name__=='__main__':main()
