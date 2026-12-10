from pathlib import Path
import json,collections
r=Path('outputs/phase2_main50_v53_live');o=r/'first_month_analysis_20261201';o.mkdir(exist_ok=True)
rows=[];issues=[];texts=[]
for d in (r/'records_prompt_v53_full_memory').iterdir():
 ns=json.loads((d/'config/run.json').read_text())['namespace'];name=ns['household']+'_'+ns['condition'];ex=json.loads((d/'execution/m001.json').read_text())['data'];key=ex['choice_id'].split('/')[1];ch=json.loads((d/'choice'/f'{key}.json').read_text())['data'];au=json.loads((d/'audit'/f'{key}.json').read_text())['data'];pl=json.loads((d/ex['plan_id']).with_suffix('.json').read_text())['data'];c=ex['calculation'];u=au['environment_understanding'];cf=au['cashflow_arithmetic'];cs=au['consistency'];eq=[];cit=[]
 for f in (d/'audit').glob('*explanation_review*.json'):
  v=json.loads(f.read_text())['data'];eq.extend(x for x in v.get('explicit_equations',{}).get('equations',[])if not x['matches'])
 for f in (d/'audit').glob('*citation_v42.json'):
  v=json.loads(f.read_text())['data'];cit.extend(x for x in v['rows']if x['status']!='MATCH')
 issue=dict(path=name,environment={k:v for k,v in u['details'].items()if not v['matches']},contract={k:v for k,v in u['contract_understanding']['details'].items()if not v['matches']},household=None if u['household_matches']else u, cashflow=None if cf['status']=='PASS'else cf,equations=eq,citations=cit,consistency_errors=cs['explanation_action']['invalid_or_duplicate_count'],factual_mismatches=cs['factual_memory']['mismatch_count'])
 if any(v for k,v in issue.items()if k!='path'):issues.append(issue)
 rows.append(dict(path=name,condition=ns['condition'],consumption=c['consumption_total_krw'],cash_consumption=c['consumption_cash_krw'],cbdc=c['cbdc_used_krw'],grant=ch['environment_understanding']['cbdc_grant_krw'],deposit=ex['action']['deposit_delta_krw'],buy=ex['action']['buy_units'],sell=ex['action']['sell_units'],plan_changed=cs['deviates_from_plan'],identity=c['liquid_asset_identity_residual_krw']))
 texts.append(dict(path=name,plan=pl['reason'],choice=ch['explanation']['text'],asset=ch['asset_payment_reason']))
summary={c:dict(n=len(v),mean_consumption=sum(x['consumption']for x in v)/len(v),deposit_in=sum(x['deposit']>0 for x in v),deposit_out=sum(x['deposit']<0 for x in v),etf_buy=sum(x['buy']>0 for x in v),cbdc_use=sum(x['cbdc'] for x in v),cbdc_grant=sum(x['grant']for x in v),plan_changed=sum(x['plan_changed']for x in v))for c in ['B','C','D0','D1']if(v:=[x for x in rows if x['condition']==c])}
for n,v in [('rows',rows),('issues',issues),('texts',sorted(texts,key=lambda x:x['path'])),('summary',summary)]: (o/(n+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False));print('ISSUE_PATHS',len(issues));print(json.dumps(issues,ensure_ascii=False)[:23000])
