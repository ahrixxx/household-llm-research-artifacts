import json,hashlib,os
from pathlib import Path
os.chdir(Path(__file__).parent)
root=Path('../outputs')
live=root/'phase2_main50_v53_live'
src=live/'completion_analysis_20261205'
def read(p):return json.loads(p.read_text())
meta={r['record_id']:r for r in read(root/'phase2_kdi590_vulnerability_20261210/rows_private.json') if r['selected']}
data=[]
index={}
for r in sorted(read(root/'phase2_main50_frozen_20261130/roster_private.json'),key=lambda r:r['sample_id']):
 h=r['sample_id']
 m=meta[r['record_id']]
 a=dict(id=h[-2:],income=int(not m['no_income']),low=int(m['deposit_under3']),band=m['representative_band'])
 data.append(a)
 for c in ['B','C','D0','D1']:
  a[c]=[]
  index[h+'_'+c]=a[c]
texts={(r['path'],r['month']):r for r in read(src/'texts_private.json')}
fields='real_consumption financial_assets_end arrears_end consumption payment cbdc_grant cbdc_expired cbdc_end cbdc_consumption cash_end deposit_end etf_end deposit_in deposit_out buy sell rent_current other_cash_spending'.split()
for r in read(src/'monthly_private.json'):
 h,c,i=r['household'],r['condition'],r['month']
 k=h+'_'+c
 t=texts[k,i]
 assert i==len(index[k])+1
 d={f:r[f] for f in fields}
 d['items']=r['consumption_items']
 d['notes']=[t[f] for f in ['plan_reason','choice','asset']]
 if i%3==0:
  ns=dict(condition=c,household=h,repeat=0)
  key=hashlib.sha256(json.dumps(ns,sort_keys=True).encode()).hexdigest()
  doc=read(live/'records_prompt_v53_full_memory'/key/'interpretation'/f'm{i:03}_reflection.json')
  assert doc['namespace']==ns
  d['notes'].append(doc['data']['text'])
 index[k].append(d)
assert len(data)==50 and len(index)==200 and all(len(a)==24 for a in index.values())
print(set(h['band'] for h in data),sum(h['income'] for h in data))
for c in ['B','C','D0','D1']:
 print(c,sum(m['real_consumption'] for h in data for m in h[c])/12e6,sum(h[c][-1]['arrears_end']>0 for h in data))
if Path('template.html').exists():
 html=Path('template.html').read_text().replace('STYLECSS',Path('design.css').read_text()).replace('APPJS',Path('app.js').read_text()).replace('DATAJSON',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c'))
 Path('index.html').write_text(html)
 Path('index.html').chmod(0o600)
