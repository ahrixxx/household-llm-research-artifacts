from pathlib import Path
import json
root=Path(__file__).resolve().parents[2]
p=root/'code/phase1_inputs/audit_phase1b_sample_capacity_20261026.py'
ns={'__file__':str(p),'__name__':'audit'}
exec(compile(p.read_text().split('current_a=')[0],'audit','exec'),ns)
links,xs,pr=ns['links'],ns['xs'],ns['protected'];excluded=pr['excluded_jobloss_income']|pr['permanent_income_exclusion']
sets={'core':['직장의 파산, 폐업, 휴업 등으로 인해','계약기간 끝나서','정리해고로 인해','권고사직'],'expanded':['직장의 파산, 폐업, 휴업 등으로 인해','계약기간 끝나서','정리해고로 인해','권고사직','일거리가 없거나 적어서','명예퇴직','회사가 이사하여']}
out={}
for name,reasons in sets.items():
 rows=[r for c,r in links.items() if r['family'] not in excluded and xs[c]['supplied_realized_jobloss_path'].get('퇴직 사유') in reasons]
 out[name]={'reasons':reasons,'families':len({r['family'] for r in rows}),'events':len(rows)}
p=root/'docs/evidence/phase1b_termination_counts_20261027.json';r=json.loads(p.read_text());r['reason_defined_options']=out;r['note']='Input-only proposed counts; no sample allocation, training or API. Families are connected longitudinal household groups; qualifying event selection precedes family deduplication.';p.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps(out,ensure_ascii=False))
