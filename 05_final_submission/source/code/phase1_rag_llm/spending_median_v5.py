"""Probability-preserving two-part predictions for item-wise MAE.

The LLM estimates the full conditional median, including the zero mass.
Code checks the probability/median contract; it cannot certify calibration.
Frozen v2/v4 artifacts are unchanged. Imports never call the network.
"""
import json
from pathlib import Path

import phase1_llm_v1 as old
from phase1_rag_v1 import ITEMS
from spending_probability_draft import PKEY, MKEY, finite_number, validate_components

VERSION = 'spending_median_v5_2026_10_12'
DKEY = 'consumption_median_krw'
RULE = 'full_conditional_lower_median_zero_when_p_le_half'
PROMPTS = Path(__file__).with_name('prompts')


def system_prompt(task, wording='original'):
    if task not in ('1a', '1b') or wording not in ('original', 'paraphrase'):
        raise ValueError('Unknown task or wording')
    common = (PROMPTS / 'common_v5_two_part_median.txt').read_text().strip()
    if wording == 'paraphrase':
        lines = common.splitlines()
        lines[:2] = [
            '아래 가구의 입장에서 소비 의사결정을 추정하는 에이전트 역할을 맡아라.',
            '제공되는 정보는 다음과 같다. 입력에는 각 값이 언제 관측되었고 확인된 값인지가 표시되어 있다.',
        ]
        common = '\n'.join(lines)
    specific = (PROMPTS / f'task_{task}_v5_two_part_median.txt').read_text().strip()
    return '\n\n'.join((common, old._INPUT_GUIDE, old.PROMPT_TEXT['consumption_items'], specific))


def build_messages(task, condition, model_input, hits=None, kli_notes=None, wording='original'):
    messages = old.build_messages(task, condition, model_input, hits, kli_notes)
    messages[0]['content'] = system_prompt(task, wording)
    return messages


def validate_output(task, obj):
    if task not in ('1a', '1b'):
        raise ValueError('Unknown task')

    def block(value):
        if not isinstance(value, dict) or set(value) != {PKEY, MKEY, DKEY}:
            raise ValueError('Require probability, positive mean and full consumption median')
        components = validate_components('1a', {k: value[k] for k in (PKEY, MKEY)})
        medians = value[DKEY]
        if not isinstance(medians, dict) or set(medians) != set(ITEMS):
            raise ValueError('Require exactly 12 median items')
        for item in ITEMS:
            p, median = components[PKEY][item], medians[item]
            if not finite_number(median) or median < 0:
                raise ValueError('Full median must be finite and nonnegative')
            if p <= .5 and median != 0:
                raise ValueError('At least half probability on zero requires chosen median zero')
            if p > .5 and median <= 0:
                raise ValueError('Less than half probability on zero requires positive median')
        return {**components, DKEY: {item: medians[item] for item in ITEMS}}

    if task == '1a':
        return block(obj)
    if not isinstance(obj, dict) or set(obj) != {'year_0', 'year_1', 'year_2'}:
        raise ValueError('Require exactly three target years')
    return {f'year_{i}': block(obj[f'year_{i}']) for i in range(3)}


def parse_output(task, text):
    def invalid_constant(_):
        raise ValueError('Non-finite JSON constant')
    obj = json.loads(text, object_pairs_hook=old._pairs, parse_constant=invalid_constant)
    components = validate_output(task, obj)

    def amounts(block):
        # No history lookup, p rounding, positive-mean substitution or random draw.
        return {item: 0 if block[PKEY][item] <= .5 else block[DKEY][item] for item in ITEMS}

    raw = amounts(components) if task == '1a' else {k: amounts(v) for k, v in components.items()}
    prediction = old.parse_output(task, json.dumps(raw, allow_nan=False))
    return dict(version=VERSION, decision_rule=RULE, components=components, prediction=prediction)


class OfflineTransport:
    """Synthetic distribution fixture; never estimates household consumption."""
    identity = 'offline_synthetic_two_part_median_not_llm'

    def __call__(self, messages):
        task = next((t for t in ('1a', '1b')
                     if any(messages[0]['content'] == system_prompt(t, w)
                            for w in ('original', 'paraphrase'))), None)
        if task is None:
            raise ValueError('Unknown v5 system prompt')
        def block(offset=0):
            ps = [0, .2, .5, .6, .8, 1]
            probabilities = {item: ps[(i + offset) % len(ps)] for i, item in enumerate(ITEMS)}
            # Positive component Uniform(0, 200000): mean100000,
            # full median = 200000*(1 - .5/p) for p>.5.
            return {
                PKEY: probabilities,
                MKEY: {item: None if p == 0 else 100000 for item, p in probabilities.items()},
                DKEY: {item: 0 if p <= .5 else 200000 * (1 - .5 / p)
                       for item, p in probabilities.items()},
            }
        obj = block() if task == '1a' else {f'year_{i}': block(i) for i in range(3)}
        return dict(text=json.dumps(obj), model=self.identity, request_id='offline',
                    finish_reason='stop', input_tokens=0, output_tokens=0)
