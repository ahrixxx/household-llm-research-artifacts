"""Narrow lossless format normalization; originals and first violations retained."""
import json
from household_decision_v2 import parse as strict_parse

def parse(text,x):
 def pairs(ps):
  out={}
  for k,v in ps:
   if k in out:raise ValueError('Duplicate JSON key')
   out[k]=v
  return out
 def invalid(_):raise ValueError('Nonfinite JSON')
 o=json.loads(text,object_pairs_hook=pairs,parse_constant=invalid);changes=[]
 if not isinstance(o,dict):raise ValueError('Expected object')
 if o.get('type')=='json_object':del o['type'];changes.append('removed_top_type_json_object')
 for items in o.get('항목별판단',{}).values():
  if not isinstance(items,dict):continue
  for item,row in items.items():
   if isinstance(row,dict) and '크기판단근거' not in row and isinstance(row.get('크기판단거지'),str):
    row['크기판단근거']=row.pop('크기판단거지');changes.append('renamed_exact_typo_magnitude_reason')
   if isinstance(row,dict) and row.get('크기판단거절')=='':
    del row['크기판단거절'];changes.append('removed_empty_extra_field')
 result=strict_parse(json.dumps(o,ensure_ascii=False,allow_nan=False),x)
 result['format_normalizations']=changes
 result['first_format_compliant']=not changes and not result['judgment_structure_errors']
 return result
