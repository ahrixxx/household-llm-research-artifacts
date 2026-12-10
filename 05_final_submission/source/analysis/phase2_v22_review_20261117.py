"""Read-only v22 first-month review and paired analysis. Never authorizes a gate."""
import json,argparse
from pathlib import Path
from itertools import combinations
from statistics import mean,median,stdev
from phase2_integrated_v22.store import RecordStore,digest
from phase2_integrated_v22.priority import arrears_report
from phase2_v22_diagnostics_20261117 import audit_store
KINDS=('config','profile','request','response','choice','audit','execution','state','failure','event','plan','recall')
class ReadOnlyStore(RecordStore):
 def __init__(self,root,namespace):self.namespace=namespace;self.root=Path(root)/digest(namespace)
 def put(self,*a,**k):raise RuntimeError('READ_ONLY')
class MonthView:
 def __init__(self,s,horizon):self.s=s;self.namespace=s.namespace;self.horizon=horizon
 def list(self,k):return [r for r in self.s.list(k) if r['month']<=self.horizon]
 def get(self,k,key):
  r=self.s.get(k,key);return r if r is None or r['month']<=self.horizon else None

def checkpoint_entry(name,store):
 v=MonthView(store,1);records=[r for k in KINDS for r in v.list(k)]
 return dict(path=name,records_sha256=digest(records),diagnostics=audit_store(v,horizon=1))
def dist(xs):return dict(n=len(xs),mean=mean(xs) if xs else None,median=median(xs) if xs else None,household_sd=stdev(xs) if len(xs)>1 else None)

def review(root,horizon=1):
 if horizon not in range(1,25):raise ValueError('Horizon must be 1..24')
 root=Path(root);body=[];paths=[]
 for i in range(1,9):
  for c in ['B','C','D0','D1']:
   ns=dict(household=f'mini{i:02}',condition=c,repeat=0);name=f'mini{i:02}_{c}';s=ReadOnlyStore(root/'records_prompt_v22',ns)
   cfg=s.get('config','run')
   if cfg and cfg['data']['engine']!='phase2_integrated_profile_diagnostics24_v22_rent_split':raise ValueError('Not v22 records')
   body.append(checkpoint_entry(name,s));v=MonthView(s,horizon);audit=audit_store(v,horizon);executions=[r['data'] for r in v.list('execution')]
   months=[x['closing_state']['month_completed'] for x in executions]
   if months!=list(range(1,len(months)+1)):raise ValueError('Nonconsecutive execution; do not bridge missing months')
   monthly=[]
   for x in executions:
    m=x['closing_state']['month_completed'];ob=s.get('event',f'm{m:03d}_environment')['data']['observed'];a=x['action'];cal=x['calculation'];close=x['closing_state'];factor=1 if m<=12 else 111.59/114.18
    monthly.append(dict(month=m,consumption_krw=cal['consumption_total_krw'],real_consumption_krw=cal['consumption_total_krw']*factor,payment_krw=ob['cash_transfer_krw']+sum(z['amount_krw'] for z in ob['cbdc_grants']),real_payment_krw=(ob['cash_transfer_krw']+sum(z['amount_krw'] for z in ob['cbdc_grants']))*factor,housing=dict(a['housing_payment_krw']),rent_claim_krw=cal['rent_claimed_krw'],rent_arrears_krw=close['rent_arrears_krw'],total_arrears_krw=sum(close['arrears_krw'].values())+close['rent_arrears_krw'],cash_consumption_krw=cal['consumption_cash_krw'],cbdc_consumption_krw=cal['cbdc_used_krw'],deposit_delta_krw=a['deposit_delta_krw'],buy_units=a['buy_units'],sell_units=a['sell_units'],deposit_interest_krw=cal['deposit_interest_krw'],dividend_cash_krw=cal['dividend_cash_krw'],closing_state=close))
   paths.append(dict(path=name,household=ns['household'],condition=c,completed_months=len(executions),complete=len(executions)==horizon,audit=audit,months=monthly,arrears=arrears_report(executions,horizon)))
 pairs=[];index={(x['household'],x['condition']):x for x in paths}
 for left,right in combinations(['B','C','D0','D1'],2):
  differences=[];real_differences=[];ratios=[];real_ratios=[];payments=[];real_payments=[];common=[]
  for i in range(1,9):
   a,b=[index[f'mini{i:02}',c] for c in (left,right)];n=min(a['completed_months'],b['completed_months'])
   if n:common.append(dict(household=a['household'],months=n,consumption_difference_krw=sum(x['consumption_krw'] for x in b['months'][:n])-sum(x['consumption_krw'] for x in a['months'][:n])))
   if not(a['complete'] and b['complete']):continue
   diff=sum(x['consumption_krw'] for x in b['months'])-sum(x['consumption_krw'] for x in a['months']);rd=sum(x['real_consumption_krw'] for x in b['months'])-sum(x['real_consumption_krw'] for x in a['months']);differences.append(diff);real_differences.append(rd)
   if left=='B':
    p=sum(x['payment_krw'] for x in b['months']);rp=sum(x['real_payment_krw'] for x in b['months']);payments.append(p);real_payments.append(rp);ratios.append(diff/p);real_ratios.append(rd/rp)
  pairs.append(dict(comparison=right+'-'+left,complete_pair_consumption_difference=dist(differences),real_difference=dist(real_differences),household_mpc=dist(ratios) if left=='B' else None,aggregate_mpc=sum(differences)/sum(payments) if payments else None,real_household_mpc=dist(real_ratios) if left=='B' else None,real_aggregate_mpc=sum(real_differences)/sum(real_payments) if real_payments else None,common_period=common))
 cp=digest(body);saved=root/'first_month_checkpoint.json';match=json.loads(saved.read_text())['audit_sha256']==cp if saved.exists() else None
 beliefs=[r['v22_checks']['contract_understanding'] for path in paths for r in path['audit']['months'] if 'v22_checks' in r]
 belief_summary=dict(assessed_decisions=len(beliefs),assessed_fields=sum(b['assessed_fields'] for b in beliefs),mismatches=sum(b['mismatches'] for b in beliefs),decisions_with_mismatch=sum(b['mismatches']>0 for b in beliefs),behavior_verified=False,automatic_correction=False)
 return dict(contract_understanding_summary=belief_summary,version='v22_review',horizon=horizon,completed_paths=sum(p['complete'] for p in paths),executed_months=sum(p['completed_months'] for p in paths),technical_pass=all(p['audit']['technical_pass'] for p in paths),checkpoint_sha256=cp,checkpoint_matches=match,paths=paths,pairs=pairs,human_semantic_review_required=True,approval_written=False,paid_calls=0,missing_filled_as_zero=False)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('--horizon',type=int,default=1);args=p.parse_args();r=review(args.root,args.horizon)
 # Private per-household report available through Python API; CLI is aggregate only.
 print(json.dumps({k:v for k,v in r.items() if k not in ['paths','pairs']},ensure_ascii=False,indent=2))
