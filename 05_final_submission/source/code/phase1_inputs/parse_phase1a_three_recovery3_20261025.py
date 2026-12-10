"""Exact English schema aliases; preserve factual values, amounts and prose."""
import json
from parse_phase1a_three_recovery2_20261025 import parse as previous_parse
from parse_phase1a_final_recovery3_20261025 import unique
FACT=dict(zip('householdStatusObservationYear evaluationYear outputUnit pastConsumptionYear pastConsumptionUnit targetIncomeYear targetIncomeUnit targetIncomeTotal assetUnit bankDeposit memberEmploymentStatus memberEducationStatus targetYearHouseholdStatusCheck'.split(),['가구상태관측연도','평가연도','출력단위','과거소비연도','과거소비단위','목표소득연도','목표소득단위','목표소득총액','자산단위','예금','가구원취업상태','가구원교육상태','목표연도 가구상태 확인']))
ITEM=dict(zip('food diningOut publicEducation privateEducation housing healthcare cultureAndLeisure durableGoodsPurchase telecommunications clothing publicTransportation dailyNecessities'.split(),['식비','외식비','공교육비','사교육비','주거비','보건의료비','교양오락비','내구재 구입비','통신비','피복비','대중교통비','생필품 구입비']))
JUDGE=dict(zip('observationEvidence uncertainty baseYear baseConsumptionAmount changeDirection directionJudgmentBasis changeAmount sizeJudgmentBasis finalConsumptionEstimate'.split(),['관측근거','불확실성','기준연도','기준소비액','변화방향','방향판단근거','변화금액','크기판단근거','최종소비추정액']))
STATE=dict(zip('observationYear householdSize memberNumberList housingTenure housingType changeTiming'.split(),['관측연도','가구원수','가구원번호','입주형태','주택종류','변화시점']))
def rename(d,m):
    if not isinstance(d,dict) or set(d)!=set(m):raise ValueError('Unexpected alias fields')
    return {m[k]:v for k,v in d.items()}
def normalize(d):
    d=rename(d,{'factCheck':'사실확인','itemJudgments':'항목별판단'});f=rename(d['사실확인'],FACT);d['사실확인']=f
    f['가구원취업상태']=[rename(v,{'memberNumber':'가구원번호','status':'상태'}) for v in f['가구원취업상태']]
    f['가구원교육상태']=[rename(v,{'memberNumber':'가구원번호','education':'교육'}) for v in f['가구원교육상태']]
    state=f['목표연도 가구상태 확인'];f['목표연도 가구상태 확인']=[rename(v,STATE) for v in (state if isinstance(state,list) else [state])]
    for year,items in d['항목별판단'].items():
        out=rename(items,ITEM)
        for k,v in out.items():
            v=rename(v,JUDGE);v['관측근거']=[rename(e,{'path':'경로','value':'값'}) for e in v['관측근거']]
            v['변화방향']={'increase':'증가','decrease':'감소','maintain':'유지'}[v['변화방향']];out[k]=v
        d['항목별판단'][year]=out
    return d
def parse(text,x):
    try:return previous_parse(text,x)
    except (ValueError,TypeError):pass
    d=normalize(json.loads(text,object_pairs_hook=unique))
    p=previous_parse(json.dumps(d,ensure_ascii=False,allow_nan=False),x)
    if p['judgment_structure_errors']:raise ValueError('Incomplete judgments')
    p['format_normalizations'].append('exact_english_schema_aliases_and_direction_enums_single_target_state_list')
    p['first_format_compliant']=False
    return p
