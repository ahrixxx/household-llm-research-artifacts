"""Read-only first-batch four-month analysis. No model calls or continuation approval."""
import json,csv,collections,statistics,hashlib
from pathlib import Path
import phase2_main100_aggregate_20261130 as agg
ROOT=Path(__file__).resolve().parents[1];LIVE=ROOT/'outputs/phase2_main50_v53_live';OUT=LIVE/'completion_analysis_20261205'
def read(d,k):return json.loads((d/(k+'.json')).read_text())['data']
def main():
 OUT.mkdir(exist_ok=False);paths=[];readers=[];monthly=[];texts=[];diagnostics=[];refcounts=collections.Counter();choice_citations=collections.Counter();raw_hashes={}
 for p in (LIVE/agg.RECORDS).glob('*/response/*.json'):raw_hashes[str(p.relative_to(LIVE))]=agg.sha(p)
 for r,c,e in agg.environments([x for x in agg.roster()if x['batch']==1]):
  ns=dict(household=r['sample_id'],condition=c,repeat=0);reader=agg.Reader(LIVE,ns);readers.append(reader);p=agg.read_path(reader,r,c,e);assert p['technical_error']is None and p['completed_cycles']==24,(r['sample_id'],c,p['technical_error']);paths.append(p);d=reader.root
  for m,z in enumerate(p['months'],1):
   ex=reader.get('execution',f'm{m:03d}');key=ex['choice_id'].split('/')[1];choice=reader.get('choice',key);au=reader.get('audit',key);plan=reader.get(*ex['plan_id'].split('/'));state=e.initial_state()if m==1 else reader.get('state',f'm{m-1:03d}_close');obs=e.observe(state,m)
   z=dict(z,household=r['sample_id'],condition=c,requested_deposit=ex['requested_action']['deposit_delta_krw'],plan_changed=au['consistency']['deviates_from_plan']);monthly.append(z)
   origin=reader.get('audit',key+'_response_origin');responsekey=origin['final_response_id'].split('/')[1]if origin else key
   ca=reader.get('audit',responsekey+'_citation_v42')
   if ca:
    for x in ca['rows']:choice_citations[x['status']]+=1
   u=au['environment_understanding'];cf=au['cashflow_arithmetic'];cons=au['consistency']
   issue=dict(household=r['sample_id'],condition=c,month=m,environment={k:v for k,v in u['details'].items()if not v['matches']},contract={k:v for k,v in u['contract_understanding']['details'].items()if not v['matches']},household_mismatch=u['household_matches']is False,cashflow=None if cf['status']=='PASS'else cf,choice_execution_match=(choice['action']==ex['requested_action']),action_claim_errors=cons['explanation_action']['invalid_or_duplicate_count'])
   if issue['environment']or issue['contract']or issue['household_mismatch']or issue['cashflow']or not issue['choice_execution_match']or issue['action_claim_errors']:diagnostics.append(issue)
   texts.append(dict(path=r['sample_id']+'_'+c,month=m,plan_reason=plan['reason'],choice=choice['explanation']['text'],asset=choice['asset_payment_reason'],reflection=reader.get('interpretation','m003_reflection')if m==4 else None))
  
  for rk in reader.keys('audit'):
   if rk.endswith('_reflection'):
    ref=reader.get('audit',rk)
    if 'claim_count' in ref:refcounts['records']+=1;refcounts['claims']+=ref['claim_count'];refcounts['mismatches']+=ref['mismatch_count']
 cp=json.loads((LIVE/'cognition_checkpoint.json').read_text());assert cp['complete_boundary4']and cp['technical_pass']
 changes=[]
 for p in paths:
  a,b=p['months'][2:4];changes.append(dict(household=p['household'],condition=p['condition'],consumption=a['consumption']!=b['consumption'],items=a['consumption_items']!=b['consumption_items'],deposit=(a['deposit_in'],a['deposit_out'])!=(b['deposit_in'],b['deposit_out']),etf=(a['buy_units'],a['sell_units'])!=(b['buy_units'],b['sell_units'])))
 summary={}
 for c in agg.CONDITIONS:
  ps=[p for p in paths if p['condition']==c];ms=[x for x in monthly if x['condition']==c];ts=[agg.totals(p['months'])for p in ps]
  summary[c]=dict(households=50,path_months=1200,monthly_mean_consumption=statistics.mean(x['consumption']for x in ms),cumulative_consumption=agg.dist(t['consumption']for t in ts),constant_total_paths=sum(len(set(x['consumption']for x in p['months']))==1 for p in ps),constant_item_paths=sum(all(x['consumption_items']==p['months'][0]['consumption_items']for x in p['months'])for p in ps),deposit_in_months=sum(x['deposit_in']>0 for x in ms),deposit_out_months=sum(x['deposit_out']>0 for x in ms),deposit_in_paths=sum(any(x['deposit_in']>0 for x in p['months'])for p in ps),etf_buy_months=sum(x['buy_units']>0 for x in ms),etf_buy_paths=sum(any(x['buy_units']>0 for x in p['months'])for p in ps),etf_sell_months=sum(x['sell_units']>0 for x in ms),cbdc_grant=sum(x['cbdc_grant']for x in ms),cbdc_used=sum(x['cbdc_consumption']for x in ms),cbdc_expired=sum(x['cbdc_expired']for x in ms),cbdc_end=sum(p['months'][-1]['cbdc_end']for p in ps),mean_financial_assets_end=statistics.mean(t['financial_assets_end']for t in ts),arrears_end_paths=sum(t['arrears_end']>0 for t in ts),deposit_interest_total=sum(x['interest']for x in ms),changes3to4={k:sum(x[k]for x in changes if x['condition']==c)for k in ['consumption','items','deposit','etf']})
 pairs=agg.compare(paths,24)
 sensitivity=agg.compare([p for p in paths if p['household']!='main027'],24)
 (OUT/'sensitivity49_private.json').write_text(json.dumps(sensitivity,ensure_ascii=False,indent=2))
 assert all(s.verify_unchanged()for s in readers)
 assert all(agg.sha(LIVE/p)==h for p,h in raw_hashes.items())
 budget=json.loads((LIVE/'budget_cny.json').read_text())
 from decimal import Decimal
 cost=str(sum(Decimal(str(v['charge_or_reservation_cny']))for v in budget['requests'].values()))
 result=dict(executions=4800,cycles=4800,paths=200,technical_memory_pass=cp['technical_pass'],reflection_count=refcounts['records'],reflection_claim_audit=dict(refcounts),final_choice_citations=dict(choice_citations),condition_summary=summary,changes3to4={k:sum(x[k]for x in changes)for k in ['consumption','items','deposit','etf']},diagnostic_rows=len(diagnostics),budget_including_reservations_cny=cost,source_bytes_unchanged=True,paid_calls=0,full_semantic_approval=False,causal_memory_effect_identified=False)
 for n,v in [('summary',result),('pairs_private',pairs),('paths_private',paths),('diagnostics_private',diagnostics),('texts_private',texts),('monthly_private',monthly),('changes_private',changes),('source_hashes_private',{**raw_hashes,**{p:h for s in readers for p,h in s.hashes.items()}})]: (OUT/(n+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2))
 (OUT/'ui6to7_private.json').write_text(json.dumps({c:agg.dist(p['months'][6]['consumption']-p['months'][5]['consumption'] for p in paths if p['condition']==c) for c in agg.CONDITIONS},ensure_ascii=False,indent=2))
 print(json.dumps(result,ensure_ascii=False))
 print('PAIRS',json.dumps([dict(pair=p['comparison'],consumption=p['difference_statistics']['consumption'],mpc=p['mpc'])for p in pairs],ensure_ascii=False))
if __name__=='__main__':main()
