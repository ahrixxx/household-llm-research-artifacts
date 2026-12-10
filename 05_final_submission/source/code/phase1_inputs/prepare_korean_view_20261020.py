"""Prepare offline Korean household views, not paid-run requests."""
import sys,json,re,hashlib
from pathlib import Path
import openpyxl
from korean_household_v1 import ROOT,korean_view,ITEMS,decode_consumption_items
OUT=ROOT/'outputs/phase1_inputs/korean_view_v1_20261020'
REF=ROOT/'data/reference/klips_input_labels_20261020.json'
PUB=ROOT/'docs/evidence/korean_input_view_2026_10_20.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 if OUT.exists() or PUB.exists():raise FileExistsError('Immutable bundle')
 book=Path(__import__('os').environ['KLIPS_CODEBOOK_PATH']);w=openpyxl.load_workbook(book,read_only=True,data_only=True)
 reasons={};active=False
 for row in w['직업력'].iter_rows(max_col=7,values_only=True):
  if row[2]:active=str(row[2]).strip()=='j602'
  if active and row[3]:
   m=re.match(r'\((\d+)\)\s*(.*)',str(row[3]))
   if m:reasons[m[1]]=m[2].strip()
 occ={};refs={}
 for i,row in enumerate(w['직업'].iter_rows(max_col=20,values_only=True),1):
  for rev,c,l in [(5,16,17),(6,6,7),(7,1,2)]:
   code=str(row[c]).strip()
   if code.isdigit() and row[l]:
    key=str(rev);occ.setdefault(key,{})[code]=str(row[l]).strip();refs[f'{rev}:{code}']=f'직업 row{i} columns{c+1}/{l+1}'
 assert occ['5']['512']=='소매업체 판매 종사자' and occ['5']['315']=='계수사무 종사자'
 ref={'source':str(book),'sha256':sha(book),'reasons':reasons,'occupations':occ,'occupation_sources':refs}
 if REF.exists():assert json.loads(REF.read_text())==ref
 else:REF.write_text(json.dumps(ref,ensure_ascii=False,indent=2)+'\n')
 OUT.mkdir(parents=True);counts={};sources={str(REF):sha(REF)};examples=0
 for task in ['1a','1b']:
  p=ROOT/f'outputs/phase1_evaluation_v1/allitem_diagnostic_2y_recovery4_20261019/inputs/{task}/requests.jsonl';sources[str(p)]=sha(p);result=[]
  for line in p.open():
   r=json.loads(line);x=json.loads(next(m['content'] for m in r['messages'] if m['role']=='user'))['target_household'];before=json.dumps(x,sort_keys=True)
   v=korean_view(x,ref);assert before==json.dumps(x,sort_keys=True)
   def check(a):
    if isinstance(a,dict):
     assert 'code' not in a and 'termination_reason_code' not in a
     if 'items' in a:assert set(a['items'])==set(ITEMS.values());assert decode_consumption_items(a['items']) is not None
     for z in a.values():check(z)
    elif isinstance(a,list):
     for z in a:check(z)
   check(v)
   result.append({'key':r['key'],'household_input':v})
  (OUT/f'{task}_household_views.jsonl').write_text(''.join(json.dumps(a,ensure_ascii=False)+'\n' for a in result));counts[task]=len(result)
 assert counts=={'1a':98,'1b':41}
 sources.update({str(Path(__file__)):sha(Path(__file__)),str(Path(__file__).with_name('korean_household_v1.py')):sha(Path(__file__).with_name('korean_household_v1.py'))})
 report={'status':'OFFLINE_INPUT_VIEWS_VERIFIED_NOT_RUNNABLE_EXPERIMENT','counts':counts,'sources':sources,'changes':['Korean survey labels, numeric categories removed from model view','KSCO5 labels restored512/315','status token Korean labels','12consumption item Korean keys and exact reverse adapter','prior-year income contribution calculated','target-calendar-year bounded gap summary; unknown remains unknown'],'old_requests_changed':False,'api_calls':0,'limitations':['New857 cohort input builder not yet constructed.','Existing code-valued diagnostic schemas require redesign before live use; old diagnostic contracts not copied into these views.','Old models/outputs not rescored.','Generic field names remain for programmatic structure; categorical and consumption values are Korean.']}
 PUB.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
