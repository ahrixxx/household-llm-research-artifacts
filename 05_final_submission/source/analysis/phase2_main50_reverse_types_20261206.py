"""Read-only descriptive heterogeneity and coverage audit; no paid execution."""
from pathlib import Path
import json,statistics,collections,hashlib
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/phase2_main50_reverse_types_20261206'
def main():
 sources={k:ROOT/p for k,p in {'roster':'outputs/phase2_main50_frozen_20261130/roster_private.json','design':'outputs/phase2_main50_frozen_20261130/summary.json','reserve':'outputs/phase2_main100_batches_20261130/summary.json','pairs':'outputs/phase2_main50_v53_live/completion_analysis_20261205/pairs_private.json','paths':'outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json'}.items()};hashes={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in sources.items()};d={k:json.loads(p.read_text()) for k,p in sources.items()};roster={r['sample_id']:r for r in d['roster']};paths={(p['household'],p['condition']):p for p in d['paths']};reports={}
 predicates={**{k:(lambda r,k=k:bool(r[k])) for k in ['debt','rent','minors','elder','ui','ict','engineering']},'ui_no':lambda r:not r['ui'],'size1':lambda r:r['household_size']==1,'size2':lambda r:r['household_size']==2,'size3plus':lambda r:r['household_size']>=3,'zero_income_debt':lambda r:r['income_band']=='zero' and r['debt'],'zero_income_zero_assets':lambda r:r['income_band']=='zero' and r['assets_band']=='zero','zero_income_rent':lambda r:r['income_band']=='zero' and r['rent'],'debt_rent':lambda r:r['debt'] and r['rent'],'zero_income_no_ui':lambda r:r['income_band']=='zero' and not r['ui']}
 for key in ['income_band','assets_band','occupation','share_band','cell']:
  for val in sorted({r[key] for r in roster.values()}):predicates[key+':'+val]=lambda r,k=key,v=val:r[k]==v
 for pair in d['pairs']:
  if pair['comparison'] not in ['D1-C','D1-D0','C-B']:continue
  dif={x['household']:x['differences']['consumption'] for x in pair['complete_households']};groups={sign:[h for h,v in dif.items() if (v<0 if sign=='lower' else v>0 if sign=='higher' else v==0)] for sign in ['lower','higher','same']};table={}
  for name,pred in predicates.items():
   ids=[h for h,r in roster.items() if pred(r)];vs=[dif[h] for h in ids];table[name]=dict(n=len(ids),lower=sum(v<0 for v in vs),higher=sum(v>0 for v in vs),same=sum(v==0 for v in vs),mean_monthly_difference=statistics.mean(vs)/24 if vs else None,median_monthly_difference=statistics.median(vs)/24 if vs else None)
  features={g:{k:statistics.median(roster[h][k] for h in hs) if hs else None for k in ['net_regular_monthly_krw','initial_liquid_krw','debt_monthly_mean_krw','rent_monthly_krw','household_size']} for g,hs in groups.items()}
  base=pair['comparison'].split('-')[1];target=pair['comparison'].split('-')[0];rows=[]
  for h in sorted(groups['lower'],key=lambda h:dif[h]):
   a=paths[h,target]['months'];b=paths[h,base]['months'];rows.append(dict(sample_id=h,**{k:roster[h][k] for k in ['income_band','assets_band','initial_liquid_krw','net_regular_monthly_krw','debt','rent','minors','ui','household_size']},difference=dif[h],first_month_difference=a[0]['consumption']-b[0]['consumption'],cbdc_expired=sum(x['cbdc_expired'] for x in a),target_arrears_end=a[-1]['arrears_end'],base_arrears_end=b[-1]['arrears_end']))
  reports[pair['comparison']]=dict(groups=groups,feature_medians=features,subgroups=table,negative_rows=rows)
 overlap=sorted(set(reports['D1-C']['groups']['lower'])&set(reports['D1-D0']['groups']['lower']))
 coverage={k:dict(candidate=v['candidate'],selected=v['selected'],expected=v['target'],candidate_pct=v['candidate']/590*100,selected_pct=v['selected']/50*100,reserve_additional=d['reserve']['balance'][k]['batch2'],if100=d['reserve']['balance'][k]['combined']) for k,v in d['design']['balance'].items()}
 result=dict(reports=reports,negative_in_both=overlap,coverage=coverage,candidate_cells=d['design']['candidate_cells'],selected_cells=d['design']['selected_cells'],reserve_cells=d['reserve']['combined_cells'],candidates=590,population_representative=False,paid_calls=0)
 assert hashes=={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in sources.items()}
 OUT.mkdir(exist_ok=True);(OUT/'audit_private.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));(OUT/'source_hashes.json').write_text(json.dumps(hashes,indent=2))
 for c,r in reports.items():
  print(c,'groups',r['groups'],'medians',r['feature_medians']);print('TABLE',{k:v for k,v in r['subgroups'].items() if k in ['debt','rent','minors','ui','size1','size2','size3plus','zero_income_debt','zero_income_no_ui'] or k.startswith(('income_band','assets_band'))});print('largest_negative',r['negative_rows'][:5])
 print('both',overlap);print('cells',d['design']['selected_cells']);print('crosses',{k:v for k,v in reports['D1-C']['subgroups'].items() if k.startswith('zero_income') or k=='debt_rent'})
if __name__=='__main__':main()
