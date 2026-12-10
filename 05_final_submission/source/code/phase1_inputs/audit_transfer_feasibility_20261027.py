"""Local availability audit only: no consumption effects, fits or API calls."""
from pathlib import Path
import json
import pandas as pd
ROOT=Path(__file__).resolve().parents[2]
RAW=ROOT/'data/raw/klips_1_27차_stata'
def read(w,k,cols):return pd.read_stata(RAW/f'klips{w}{k}.dta',columns=cols,convert_categoricals=False)
def base(w):
 cols=[f'hhid{w}',f'hhid{w-1}',f'h{w}2301',f'h{w}4001',f'h{w}4002',f'h{w}4003',f'h{w}4004']
 if w>=24:cols+=[f'h{w}2162']
 d=read(w,'h',cols);d=d[d[f'hhid{w}']>0];assert d[f'hhid{w}'].is_unique
 return d
H={w:base(w) for w in range(22,27)}
def available(w):
 d=H[w];p=H[w-1]
 valid=d[(d[f'hhid{w-1}']>0)&(d[f'h{w}2301']>=0)].copy()
 ambiguous=set(d.loc[d[f'hhid{w-1}'].gt(0)&d[f'hhid{w-1}'].duplicated(keep=False),f'hhid{w-1}'])
 valid=valid[~valid[f'hhid{w-1}'].isin(ambiguous)]
 valid=valid.merge(p[[f'hhid{w-1}',f'h{w-1}2301']],on=f'hhid{w-1}',validate='one_to_one')
 valid=valid[valid[f'h{w-1}2301']>=0]
 nxt=H[w+1] if w+1 in H else None
 if nxt is not None:
  good=nxt[(nxt[f'hhid{w}']>0)&(nxt[f'h{w+1}2301']>=0)]
  ambiguous_next=set(nxt.loc[nxt[f'hhid{w}'].gt(0)&nxt[f'hhid{w}'].duplicated(keep=False),f'hhid{w}'])
  good=good[~good[f'hhid{w}'].isin(ambiguous_next)]
  three=set(valid[f'hhid{w}'])&set(good[f'hhid{w}'])
 else:three=set()
 return set(valid[f'hhid{w}']),three
report={'scope':'availability only, no consumption magnitudes/effects computed','unit':'unique survey household, NOT full 27-wave linked family','consumption':'reported prior-calendar-year monthly average total living expenses; nonmissing nonnegative','link':'wave-specific historical household IDs; exclude one-to-many prior/current or current/next links','results':[]}
for w in [24,25]:
 two,three=available(w)
 for name,flag,amt in [('earned_income_tax_credit',4001,4002),('child_tax_credit',4003,4004),('covid_support_aggregate',None,2162)]:
  d=H[w];amount=d[f'h{w}{amt}'];rec=amount.gt(0)
  if flag:rec &= d[f'h{w}{flag}'].eq(1)
  ids=set(d.loc[rec,f'hhid{w}'])
  report['results'].append({'program':name,'receipt_year':w+1996,'positive_amount_households':len(ids),'pre_and_receipt_year_consumption':len(ids&two),'pre_receipt_following_year_consumption':len(ids&three)})
 # Retrospective, program-specific COVID supplement; do not sum member reports.
 a=read(w,'a',['pid',f'a{w}2302',f'a{w}2303']) if w==24 else read(w,'a',['pid',f'a{w}2345',f'a{w}2346'])
 f=f'a{w}'+('2302' if w==24 else '2345');m=f'a{w}'+('2303' if w==24 else '2346')
 p=read(w,'p',['pid',f'hhid{w}',f'hhid{w-1}']);assert p.pid.is_unique and a.pid.is_unique
 a=a.merge(p,on='pid',validate='one_to_one');a=a[a[f'hhid{w}']>0]
 any_yes=set();clean=set();conflict=set();stable=set();oldmap=H[w].set_index(f'hhid{w}')[f'hhid{w-1}']
 for hid,g in a.groupby(f'hhid{w}'):
  yes=g[f].eq(1);no=g[f].eq(2)
  if not yes.any():continue
  any_yes.add(hid)
  vals=g.loc[yes,m]
  if no.any() or vals.dropna().nunique()>1:conflict.add(hid)
  if not no.any() and vals.notna().all() and vals.gt(0).all() and vals.nunique()==1:
   clean.add(hid)
   old=g.loc[yes,f'hhid{w-1}']
   expected=oldmap.loc[hid]
   if old.gt(0).all() and old.eq(expected).all():stable.add(hid)
 report['results'].append({'program':'emergency_relief_report_2020' if w==24 else 'individual_emergency_relief_report_2021','receipt_year':w+1996,'any_yes_households':len(any_yes),'member_status_or_amount_conflict':len(conflict),'positive_consistent_report_households':len(clean),'pre_and_receipt_year_consumption':len(clean&two),'pre_receipt_following_year_consumption':len(clean&three),'also_respondent_prior_household_match_two_year':len(stable&two),'also_respondent_prior_household_match_three_year':len(stable&three),'caveat':'respondent reports not assumed administratively verified household totals; 2021 item not yet equated to a specific national scheme'})
print(json.dumps(report,ensure_ascii=False,indent=2))
(ROOT/'outputs/transfer_feasibility_20261027/summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
