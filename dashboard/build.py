"""Rebuild UBI Lab offline from the published snapshot or a local research export."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

def from_research(root):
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
    return data


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--outputs', type=Path, help='Optional local research outputs directory')
    parser.add_argument('--snapshot', type=Path, default=HERE / 'index.html')
    parser.add_argument('--out', type=Path, default=HERE / 'index.html')
    args = parser.parse_args()
    if args.outputs:
        data = from_research(args.outputs)
    else:
        snapshot = args.snapshot.read_text(encoding='utf-8')
        data, _ = json.JSONDecoder().raw_decode(snapshot.split('<script>const households=', 1)[1])
    if len(data) != 50 or {h['id'] for h in data} != {f'{i:02d}' for i in range(1, 51)}:
        raise ValueError('Expected 50 distinct household IDs')
    for h in data:
        for condition in ('B', 'C', 'D0', 'D1'):
            if len(h[condition]) != 24:
                raise ValueError('Incomplete path')
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    html = (HERE / 'template.html').read_text(encoding='utf-8')
    for token, value in [('STYLECSS', (HERE / 'design.css').read_text(encoding='utf-8')),
                         ('APPJS', (HERE / 'app.js').read_text(encoding='utf-8')),
                         ('DATAJSON', payload)]:
        if html.count(token) != 1:
            raise ValueError(token)
        html = html.replace(token, value)
    temp = args.out.with_suffix('.html.tmp')
    temp.write_bytes(html.encode('utf-8'))
    temp.replace(args.out)
    print('Built 50 households, 200 paths, 4800 monthly records.')


if __name__ == '__main__':
    build()
