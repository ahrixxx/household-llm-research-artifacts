"""Two predictive components, no adopted point forecast or sampling rule.

No training, calibration, API calls, or live-runner integration. A reported
probability is an LLM estimate, not proof of fitted statistical calibration.
"""
import json
import math
from pathlib import Path
import phase1_llm_v1 as old
from phase1_rag_v1 import ITEMS

VERSION = 'spending_probability_draft_2026_10_12'
PKEY = 'occurrence_probability'
MKEY = 'conditional_positive_mean_krw'
PROMPTS = Path(__file__).with_name('prompts')


def build_messages(task, condition, model_input, hits=None, kli_notes=None):
    if task not in ('1a','1b'):
        raise ValueError('Unknown task')
    messages=old.build_messages(task,condition,model_input,hits,kli_notes)
    common=(PROMPTS/'common_v4_probability_draft.txt').read_text().strip()
    specific=(PROMPTS/f'task_{task}_v4_probability_draft.txt').read_text().strip()
    messages[0]['content']='\n\n'.join((common,old._INPUT_GUIDE,old.PROMPT_TEXT['consumption_items'],specific))
    return messages


def finite_number(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)


def validate_components(task,obj):
    if task not in ('1a','1b'):
        raise ValueError('Unknown task')
    def validate_block(value):
        if not isinstance(value,dict) or set(value)!={PKEY,MKEY}:
            raise ValueError('Require probability and conditional positive mean only')
        for field in (PKEY,MKEY):
            if not isinstance(value[field],dict) or set(value[field])!=set(ITEMS):
                raise ValueError('Require exactly 12 items in each component')
        for item in ITEMS:
            p,mu=value[PKEY][item],value[MKEY][item]
            if not finite_number(p) or not 0<=p<=1:
                raise ValueError('Occurrence probability must be a finite number in [0,1]')
            if p==0:
                if mu is not None:
                    raise ValueError('Conditional mean undefined for exactly zero probability: use null')
            elif not finite_number(mu) or mu<=0:
                raise ValueError('Positive probability requires a finite positive conditional mean')
        return {key:{item:value[key][item] for item in ITEMS} for key in (PKEY,MKEY)}
    if task=='1a':
        return validate_block(obj)
    if not isinstance(obj,dict) or set(obj)!={'year_0','year_1','year_2'}:
        raise ValueError('Require exactly three target years')
    return {f'year_{i}':validate_block(obj[f'year_{i}']) for i in range(3)}


def parse_output(task,text):
    def invalid_constant(_):
        raise ValueError('Non-finite JSON constant')
    obj=json.loads(text,object_pairs_hook=old._pairs,parse_constant=invalid_constant)
    return dict(version=VERSION,components=validate_components(task,obj),
                status='COMPONENTS_ONLY_COMBINATION_NOT_ADOPTED')


def expected_value_candidate(task,components):
    """Explicit arithmetic illustration, never invoked by parser/live runner.

E[Y|X] = P(Y>0|X) E[Y|Y>0,X]. Not a realized draw or MAE-optimal median.
"""
    checked=validate_components(task,components)
    def combine(block):
        return {item:0 if block[PKEY][item]==0 else block[PKEY][item]*block[MKEY][item] for item in ITEMS}
    amounts=combine(checked) if task=='1a' else {key:combine(value) for key,value in checked.items()}
    return old.parse_output(task,json.dumps(amounts,allow_nan=False))
