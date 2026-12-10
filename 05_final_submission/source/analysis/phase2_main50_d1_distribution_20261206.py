"""Read-only paired D1 distribution and descriptive concentration sensitivity."""
from pathlib import Path
import json,statistics,hashlib
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'outputs/phase2_main50_v53_live/completion_analysis_20261205'
OUT=ROOT/'outputs/phase2_main50_d1_distribution_20261206'
def main():
 OUT.mkdir(exist_ok=True)
 files=['pairs_private.json','paths_private.json'];before={f:hashlib.sha256((SRC/f).read_bytes()).hexdigest() for f in files}
 pairs=json.loads((SRC/files[0]).read_text());paths=json.loads((SRC/files[1]).read_text());idx={(p['household'],p['condition']):p for p in paths};result={}
 for pair in pairs:
  if pair['comparison'] not in ['D1-C','D1-D0']:continue
  base=pair['comparison'].split('-')[1];rows=[]
  for x in pair['complete_households']:
   h=x['household'];a=idx[h,'D1']['months'];b=idx[h,base]['months'];d=x['differences']['consumption'];monthly=[u['consumption']-v['consumption'] for u,v in zip(a,b)];base_total=sum(z['consumption'] for z in b)
   assert d==sum(monthly) and len(monthly)==24
   rows.append(dict(household=h,difference=d,monthly_equivalent=d/24,relative_difference=d/base_total if base_total else None,months_higher=sum(v>0 for v in monthly),months_lower=sum(v<0 for v in monthly),months_same=sum(v==0 for v in monthly)))
  rows.sort(key=lambda x:x['difference']);v=[x['difference'] for x in rows];positive=sum(x for x in v if x>0);negative=sum(x for x in v if x<0);net=sum(v)
  result[pair['comparison']]=dict(n=50,higher=sum(x>0 for x in v),same=sum(x==0 for x in v),lower=sum(x<0 for x in v),mean=statistics.mean(v),median=statistics.median(v),q25=statistics.quantiles(v,n=4,method='inclusive')[0],q75=statistics.quantiles(v,n=4,method='inclusive')[2],mean_exclude_top1=statistics.mean(v[:-1]),mean_exclude_top5=statistics.mean(v[:-5]),mean_exclude_top10=statistics.mean(v[:-10]),trimmed_mean_remove_each_tail5=statistics.mean(v[5:-5]),positive_sum=positive,negative_sum=negative,net_sum=net,top5_positive_share=sum(v[-5:])/positive,top5_net_share=sum(v[-5:])/net,all_months_higher=sum(x['months_higher']==24 for x in rows),majority_months_higher=sum(x['months_higher']>12 for x in rows),median_relative=statistics.median(x['relative_difference'] for x in rows if x['relative_difference'] is not None),rows=rows)
 assert all(hashlib.sha256((SRC/f).read_bytes()).hexdigest()==h for f,h in before.items())
 (OUT/'results_private.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));(OUT/'source_hashes.json').write_text(json.dumps(before,indent=2))
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axes=plt.subplots(1,2,figsize=(12,4.5))
 for ax,(label,z) in zip(axes,result.items()):
  vs=[x['monthly_equivalent']/10000 for x in z['rows']];ax.bar(range(1,51),vs,color=['#267b92' if x>0 else '#c96352' if x<0 else '#aaa' for x in vs]);ax.axhline(0,color='black',lw=.8);ax.axhline(z['mean']/24/10000,color='#7950a0',ls='--',label='Mean');ax.axhline(z['median']/24/10000,color='#d18a16',ls=':',label='Median');ax.set(title=label,xlabel='Households sorted by difference',ylabel='Monthly equivalent difference (10,000 KRW)');ax.legend();ax.grid(axis='y',alpha=.15)
 fig.tight_layout();fig.savefig(OUT/'d1_distribution.png',dpi=170)
 print(json.dumps({k:{a:b for a,b in v.items() if a!='rows'} for k,v in result.items()},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
