"""Summarize source-screen evidence after household witness review; no paid calls."""
import json,collections
from pathlib import Path
R=Path(__file__).resolve().parents[1];O=R/'outputs/phase2_main50_etf_reason_screen_20261208'
def main():
 rows=json.loads((O/'texts_private.json').read_text());valid=json.loads((O/'validation.json').read_text());assert valid['rows']==4800 and valid['verified_records']==11200 and not valid['failed']
 # Witness sentences for all47 eligible households reviewed in the chat, including
 # full-text follow-up for012/028/039/044/048 and focused cases001/011/010/042.
 # These are stated reasons, not inferred preferences or proof of optimality.
 ids=sorted({x['household'] for x in rows});out=[]
 for h in ids:
  z=[x for x in rows if x['household']==h and x['eligible']];c=[x for x in z if x['condition']=='C'];alt=[x for x in z if x['alternative_buy_units']>0]
  out.append(dict(household=h,eligible=bool(z),eligible_months=len(z),cash_eligible=bool(c),stated_reasons_any={k:any(x['candidates'].get(k) for x in z) for k in ['future_funding','risk','deposit_features']},stated_reasons_cash={k:any(x['candidates'].get(k) for x in c) for k in ['future_funding','risk','deposit_features']},explicit_etf_alternative_any=bool(alt),explicit_etf_alternative_cash=any(x['alternative_buy_units']>0 for x in c),alternative_sources=[dict(condition=x['condition'],month=x['month'],buy_units=x['alternative_buy_units']) for x in alt],status='STATED_REASON_WITNESSES_REVIEWED' if z else 'NO_ELIGIBLE_MONTH_NOT_UNKNOWN_MOTIVE'))
 assert len(out)==50 and sum(x['eligible'] for x in out)==47
 summary=dict(households=50,eligible_households=47,eligible_cash_households=sum(x['cash_eligible'] for x in out),eligible_months=sum(x['eligible'] for x in rows),reason_households_any={k:sum(x['stated_reasons_any'][k] for x in out) for k in ['future_funding','risk','deposit_features']},reason_households_cash={k:sum(x['stated_reasons_cash'][k] for x in out) for k in ['future_funding','risk','deposit_features']},explicit_etf_alternative_any=sum(x['explicit_etf_alternative_any'] for x in out),explicit_etf_alternative_cash=sum(x['explicit_etf_alternative_cash'] for x in out),alternative_months=sum(x['eligible'] and x['alternative_buy_units']>0 for x in rows),source_records=11200,paid_calls=0,all_free_text_semantically_certified=False,unknown_true_motives_not_counted_as_clear=True)
 (O/'classification_private.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));(O/'classification_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
