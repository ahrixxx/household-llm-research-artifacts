import json
from parse_phase1a_three_recovery22_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique

def exact_duplicates(pairs):
 d={}
 for k,v in pairs:
  if k in d and not (k=="변화금액" and type(v) is int and type(d[k]) is int and d[k]==v):raise ValueError("Conflicting duplicate")
  d[k]=v
 return d

def normalize(text):
 o=json.loads(text,object_pairs_hook=exact_duplicates)
 j=o['항목별판단']['2023']['대중교통비']
 expected={'관측근거','불확실성','기준연도','기준소비액','변화방향','방향판단근거','변화금액','크기판단거','크기판단근거','최종소비추정액'}
 if set(j)!=expected or not isinstance(j['크기판단거'],str) or j['크기판단거']!=j['크기판단근거']:raise ValueError('Not identical duplicate')
 del j['크기판단거']
 return json.dumps(o,ensure_ascii=False)

def parse(text,x):
 try:return previous_parse(text,x)
 except (ValueError,TypeError,KeyError):pass
 p=previous_parse(normalize(text),x)
 if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
 p.setdefault('format_normalizations',[]).append('identical_transport_magnitude_typo_duplicate')
 p['first_format_compliant']=False
 return p
