"""Model-facing profile cleanup only; economic rules inherit the verified adapter."""
from phase2_v34_net_income_20261120 import NetIncomeEnvironment


class Environment(NetIncomeEnvironment):
    def public_profile(self, profile):
        result = super().public_profile(profile)
        contract = self.contract()
        payment = contract['mandatory_payment_policy']
        if payment['forced_etf_sale'] or payment['new_borrowing']:
            raise ValueError('Unexpected payment policy: review profile wording')
        if payment['insufficient_resources'] != 'partial payment and carry arrears; continue observation':
            raise ValueError('Unexpected arrears policy: review profile wording')
        if contract['late_cost_policy']['no_forced_liquidation'] is not False:
            raise ValueError('Expected current automatic deposit financing policy')
        scenario = result['scenario']
        scenario['arrears'] = (
            '현재 납부·자동 예금인출·부분납부·미납 이월은 environment_contract.mandatory_payment_policy를 따른다. '
            '연체비용은 environment_contract.late_cost_policy와 당월 제공 청구를 따른다. '
            '납부순서·보호한도는 소비 최소액이 아니며, 자동 예금인출과 자발 인출을 구분한다. '
            'ETF 강제매도·신규차입은 없다. 자원 부족 시 미납을 기록하고 관찰을 계속한다.'
        )
        scenario['terminal'] = (
            '24개월은 관찰 종료이며 생활 종료가 아니다. 종료만을 이유로 자산을 청산하지 않는다. '
            '기간 중 의무납부를 위한 자동 예금인출과 관찰 종료 시 청산은 다른 개념이다. '
            '관찰 이후 정책 기대는 environment_contract.post_observation_policy_expectation을 따르고 '
            'D1 개별 지급분의 기존 만료 규칙은 유지한다.'
        )
        return result
