"""Deterministic labelled stocks and flows; no model-written numeric report."""
def balance_table(opened, preview, *, realized=False):
    if not preview['valid']:
        return None
    c=preview['calculation'];a=preview['requested_action'];paid=preview['mandatory_payment']
    voluntary=a['deposit_delta_krw'];automatic=paid['automatic_deposit_withdrawal_krw']
    executed=c['deposit_delta_krw']
    assert executed==voluntary-automatic
    deposit_after=opened['deposit_krw']+executed
    cash_nonfinancial=c['cash_required_krw']-c['buy_gross_krw']-c['buy_fee_krw']
    etf_net=c['sale_gross_krw']-c['sell_fee_krw']-c['buy_gross_krw']-c['buy_fee_krw']
    cash_after=opened['cash_krw']-executed+etf_net-cash_nonfinancial
    assert cash_after==c['cash_available_krw']-c['cash_required_krw']
    close=preview['closing_state']
    return dict(
        basis='거래 전은 당월 소득 반영 후 월초. 거래 후는 모든 선택·강제납부 반영 후, 월말 수익 반영 전. 신규 입출금은 잔액이 아님.',
        deposit=dict(before_transactions_krw=opened['deposit_krw'],selected_deposit_krw=max(0,voluntary),selected_withdrawal_krw=max(0,-voluntary),automatic_withdrawal_krw=automatic,after_transactions_before_returns_krw=deposit_after,month_end_return_credit_krw=close['deposit_krw']-deposit_after if realized else None,closing_balance_krw=close['deposit_krw'] if realized else None),
        cash=dict(before_transactions_income_already_included_krw=opened['cash_krw'],deposit_transfer_net_cash_change_krw=-executed,etf_trade_net_cash_change_krw=etf_net,nonfinancial_cash_outflow_krw=cash_nonfinancial,after_transactions_before_returns_krw=cash_after,month_end_return_credit_krw=close['cash_krw']-cash_after if realized else None,closing_balance_krw=close['cash_krw'] if realized else None),
        human_readable_rows=[
            ['예금: 거래 전 잔액',opened['deposit_krw']],
            ['예금: 이번 달 선택 입금',max(0,voluntary)],
            ['예금: 이번 달 선택 인출',max(0,-voluntary)],
            ['예금: 시스템 자동 인출',automatic],
            ['예금: 거래 후 잔액(월말 이자 전)',deposit_after],
            ['현금: 소득 반영 후 거래 전 잔액',opened['cash_krw']],
            ['현금: 모든 거래 후 잔액(월말 수익 전)',cash_after]],
        month_end_returns_known=realized,numbers_generated_by='common_ledger',prose_not_certified=True)
