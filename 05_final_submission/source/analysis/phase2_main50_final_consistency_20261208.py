"""Offline independent checks of publication tables, plot data and selected prose claims."""
import json,hashlib,re,statistics as st
from pathlib import Path
from itertools import combinations
R=Path(__file__).resolve().parents[1];O=R/'outputs/phase2_main50_final_consistency_20261208';O.mkdir(exist_ok=True)
SRC=R/'outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json'
raw=SRC.read_bytes();sha=hashlib.sha256(raw).hexdigest();ps=json.loads(raw);P={(p['household'],p['condition']):p for p in ps};hs=sorted({h for h,c in P});cs=['B','C','D0','D1'];checks=[]
def check(label,actual,expected,tol=1e-6):
 if isinstance(actual,list) and isinstance(expected,list) and all(isinstance(x,(float,int)) for x in actual+expected):
  ok=len(actual)==len(expected) and all(abs(a-b)<=1e-9 for a,b in zip(actual,expected))
 else:ok=abs(actual-expected)<=tol if isinstance(actual,(float,int)) and isinstance(expected,(float,int)) else actual==expected
 checks.append(dict(label=label,actual=actual,expected=expected,pass_check=ok))
def table_rows(path):
 return [[v.strip().replace('−','-') for v in line.strip('|').split('|')] for line in path.read_text().splitlines() if line.startswith('|')]
check('unique households',len(hs),50);check('unique paths',len(P),200)
for p in ps:
 check('months '+p['household']+p['condition'],[m['month'] for m in p['months']],list(range(1,25)))
 for m in p['months']:
  tag=p['household']+p['condition']+str(m['month'])
  check('real conversion '+tag,m['real_consumption'],m['consumption']*(1 if m['month']<=12 else 111.59/114.18),.001)
  check('payment conversion '+tag,m['real_payment'],m['payment']*(1 if m['month']<=12 else 111.59/114.18),.001)
  check('items '+tag,sum(m['consumption_items'].values()),m['consumption'])
  check('payment split '+tag,m['cash_consumption']+m['cbdc_consumption'],m['consumption'])
  check('assets '+tag,m['cash_end']+m['deposit_end']+m['etf_end'],m['financial_assets_end'],.001)
v={c:[sum(m['consumption']*(1 if m['month']<=12 else 111.59/114.18) for m in P[h,c]['months'])/240000 for h in hs] for c in cs}
rows=table_rows(R/'research/phase2_main50_paper_tables_figures_20261208.md')
srows=table_rows(R/'research/phase2_main50_results_synthesis_20261208.md')
levels={};pairs={}
for c in cs:
 row=next(r for r in rows if r[0].startswith(c+' '))
 exp=[st.mean(v[c]),st.median(v[c]),st.stdev(v[c]),st.mean(P[h,c]['months'][-1]['financial_assets_end'] for h in hs)/10000];levels[c]=exp
 for j,x in enumerate(exp):check('table1 '+c+' col'+str(j),row[j+1],f'{x:.2f}')
for a,b in combinations(cs,2):
 key=b+'-'+a;d=[v[b][i]-v[a][i] for i in range(50)];exp=[f'{st.mean(d):+.2f}',f'{st.median(d):+.2f}',f'{st.stdev(d):.2f}',str(sum(x>1e-7 for x in d)),str(sum(abs(x)<=1e-7 for x in d)),str(sum(x< -1e-7 for x in d))];pairs[key]=exp
 row=next(r for r in rows if r[0]==key);check('table2 '+key,row[1:],exp)
 row=next(r for r in srows if r[0]==key);check('synthesis pair mean '+key,row[1],exp[0]);check('synthesis pair median '+key,row[2],exp[1]);check('synthesis pair positive '+key,row[3].split('/')[0],exp[3])
ratios={};finance={}
for c in cs:
 mm=[m for h in hs for m in P[h,c]['months']];end=[P[h,c]['months'][-1] for h in hs]
 finance[c]=dict(assets=st.mean(m['financial_assets_end'] for m in end)/10000,deposit_hh=sum(any(m['deposit_in']>0 for m in P[h,c]['months']) for h in hs),etf_hh=sum(any(m['buy']>0 for m in P[h,c]['months']) for h in hs),arrears_hh=sum(m['arrears_end']>0 for m in end))
 if c!='B':
  num=sum(m['real_consumption'] for m in mm)-sum(m['real_consumption'] for h in hs for m in P[h,'B']['months']);den=sum(m['real_payment'] for m in mm)-sum(m['real_payment'] for h in hs for m in P[h,'B']['months']);ratios[c]=num/den*100
 if c.startswith('D'):
  grant=sum(m['cbdc_grant'] for m in mm);used=sum(m['cbdc_consumption'] for m in mm);expired=sum(m['cbdc_expired'] for m in mm);remain=sum(m['cbdc_end'] for m in end)
  check('CBDC conservation '+c,used+expired+remain,grant,.001);ratios[c+'_use_expire_end']=[100*x/grant for x in [used,expired,remain]]
# Check displayed prose values against independent computations (not all prose semantics).
text=(R/'research/phase2_main50_results_synthesis_20261208.md').read_text()
for c,val in ratios.items():
 if isinstance(val,float):check('prose response ratio '+c, bool(re.search(re.escape(c)+r'\s*'+re.escape(f'{val:.2f}')+'%',text)),True)
for key,label in [('assets','기말 금융자산'),('deposit_hh','예금 입금 경험'),('etf_hh','ETF 매수 경험')]:
 row=next(r for r in srows if label in r[0]);check('synthesis '+key,row[1:],[f'{finance[c][key]:.2f}' if key=='assets' else str(finance[c][key]) for c in cs])
ui=json.loads((R/'outputs/phase2_main50_time_empirical_20261208/audit.json').read_text())['ui']
for c in cs:
 uh=[]
 for f in (R/'outputs/phase2_main50_v53_live/records_prompt_v53_full_memory').glob('*/config/run.json'):
  cfg=json.loads(f.read_text());ns=cfg['namespace']
  if ns['condition']==c and any(cfg['data']['environment']['ui_schedule']):
   schedule=cfg['data']['environment']['ui_schedule'];check('UI ends6 '+ns['household']+c,max(i+1 for i,x in enumerate(schedule) if x),6);uh.append(ns['household'])
 check('UI n '+c,len(uh),40)
 pct=(sum(P[h,c]['months'][6]['consumption'] for h in uh)/sum(P[h,c]['months'][5]['consumption'] for h in uh)-1)*100
 check('UI aggregate '+c,pct,ui[c]['aggregate_pct']);check('UI prose '+c,f'{abs(pct):.2f}%' in text,True)
fig=R/'outputs/phase2_main50_paper_figures_v2_20261208/plot_data.json'
if fig.exists():
 plots=json.loads(fig.read_text())
 for i,c in enumerate(cs):
  scatter=plots['figure1_consumption_distribution'][0]['collections'][2*i]['offsets'];check('figure1 points '+c,[x[1] for x in scatter],v[c])
 for i,(a,b) in enumerate([('B','C'),('C','D0'),('D0','D1')]):
  bars=plots['figure2_paired_differences'][i]['bars'];expected=sorted(v[b][j]-v[a][j] for j in range(50));check('figure2 bars '+b+'-'+a,bars,expected)
 for panel,k in enumerate(['real_consumption','financial_assets_end']):
  for i,c in enumerate(cs):
   line=plots['figure3_time_paths'][panel]['lines'][i];check('figure3 x '+k+c,line['x'],list(range(1,25)));check('figure3 y '+k+c,line['y'],[st.mean(P[h,c]['months'][j][k] for h in hs)/10000 for j in range(24)])
# Supplementary values cited by the synthesis; use final, not interim optimizer horizon.
safe=json.loads((R/'outputs/phase2_main50_safe_comparison_20261208/summary.json').read_text())
scope=json.loads((R/'outputs/phase2_main50_spending_scope_20261208/summary.json').read_text())
sens=json.loads((R/'outputs/phase2_main50_assumption_sensitivity_20261208/summary.json').read_text())['longest_horizon_results']
for label,x in [('safe model',safe['stats']['benchmark']['consumption']['mean']/240000),('safe llm',safe['stats']['llm']['consumption']['mean']/240000),('combined',scope['means']['combined']/240000),('sensitivity low',min(x['mean_monthly_wan'] for x in sens.values())),('sensitivity high',max(x['mean_monthly_wan'] for x in sens.values()))]:
 check('supplement prose '+label,bool(re.search(re.escape(f'{x:.2f}')+r'(?:만원|~)',text)),True)
check('combined lower count',str(scope['llm_lower_after'])+'/50' in text,True)
for c,count in [('D0',49),('D1',47)]:
 n=sum(P[h,'C']['months'][-1]['financial_assets_end']>P[h,c]['months'][-1]['financial_assets_end'] for h in hs);check('C assets larger '+c,n,count)
for c in ['D0','D1']:
 for val in ratios[c+'_use_expire_end']:
  if val:check('CBDC displayed rate '+c+str(round(val,2)),f'{val:.2f}%' in text,True)
# Sum eligible and ineligible differences reconciles to total pair difference.
parts=json.loads((R/'outputs/phase2_main50_time_empirical_20261208/audit.json').read_text())['eligible_comparison_real']['24']
check('eligible plus ineligible',parts['eligible']['mean']+parts['ineligible']['mean'],st.mean(v['D0'][i]-v['C'][i] for i in range(50))*240000,.001)
for k in ['eligible','ineligible']:check('allocation prose '+k,f"{abs(parts[k]['mean'])/10000:.2f}만원" in text,True)
check('source unchanged',hashlib.sha256(SRC.read_bytes()).hexdigest(),sha)
result=dict(checks=len(checks),failed=[x for x in checks if not x['pass_check']],levels=levels,pairs=pairs,ratios=ratios,finance=finance,source_sha256=sha,plot_data_checked=fig.exists(),paid_calls=0)
(O/'checks_private.json').write_text(json.dumps(checks,ensure_ascii=False));(O/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(dict(checks=len(checks),failed_labels=[x['label'] for x in result['failed']],plot_data_checked=fig.exists(),source_unchanged=True),ensure_ascii=False));assert not result['failed']
