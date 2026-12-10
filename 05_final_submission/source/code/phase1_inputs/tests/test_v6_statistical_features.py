"""Boundary checks for the new-cohort statistical comparison."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compare_v6_newcohort_baselines_20261020 as m


class Features(unittest.TestCase):
    def sample(self):
        return {
            'event_year': 2010, 'target_years': [2010],
            'past_observations': [{
                'reference_year': 2009,
                'consumption': {'reference_year': 2009, 'items': {'식비': 100000}},
                'income': {'reference_year': 2009, 'total_krw': 12000000},
            }],
            'supplied_realized_household_income': [
                {'reference_year': 2010, 'components_krw': {'labor': 6000000}}],
            'household_before_event': {
                'interview_year': 2009, 'housing_tenure': '전세',
                'assets': {'bank_deposit': {'amount_krw': None}}},
        }

    def test_monetary_observation_year_and_missingness(self):
        f=m.feature_row(self.sample(),2010)
        self.assertAlmostEqual(f['input/past_observations/relative_year_0/consumption/items/식비'],
                               10*m.factor(2009))
        self.assertAlmostEqual(f['input/supplied_realized_household_income/relative_year_1/components_krw/labor'],
                               600*m.factor(2010))
        self.assertIsNone(f['input/household_before_event/assets/bank_deposit/amount_krw'])
        self.assertEqual(f['input/household_before_event/housing_tenure'],'전세')

    def test_history_position_does_not_change_anchor_feature(self):
        x=self.sample()
        f=m.feature_row(x,2010)
        x['past_observations'].insert(0,{
            'reference_year':2008,
            'consumption':{'reference_year':2008,'items':{'식비':50000}}})
        g=m.feature_row(x,2010)
        key='input/past_observations/relative_year_0/consumption/items/식비'
        self.assertEqual(f[key],g[key])
        self.assertEqual(f['requested/baseline_consumption/items/식비'],
                         g['requested/baseline_consumption/items/식비'])

    def test_requested_income_selected_by_year(self):
        x=self.sample()
        x['target_years']=[2010,2011]
        x['supplied_realized_household_income'].append(
            {'reference_year':2011,'components_krw':{'labor':9000000}})
        f=m.feature_row(x,2011)
        self.assertAlmostEqual(f['requested/income/components_krw/labor'],900*m.factor(2011))

    def test_prose_and_target_identifiers_cannot_enter_features(self):
        x=self.sample()
        y=copy.deepcopy(x)
        y['주의']='A different instruction is metadata, not a category.'
        self.assertEqual(m.feature_row(x,2010),m.feature_row(y,2010))
        y['observed_output']={'consumption': 999}
        with self.assertRaises(AssertionError):
            m.feature_row(y,2010)

    def test_family_event_year_weights(self):
        rows=[{'family':'A','case_id':'a1'}, {'family':'A','case_id':'a1'},
              {'family':'A','case_id':'a2'}, {'family':'B','case_id':'b1'}]
        self.assertEqual(m.weights(rows).tolist(), [.25,.25,.5,1.])

    def test_fill_never_learns_from_query(self):
        fill=m.Fill().fit([{'amount':2.,'category':'a'}, {'amount':4.,'category':'b'}])
        result=fill.transform([{'amount':None,'category':'new','query_only':999}])[0]
        self.assertEqual(result['amount'],3.)
        self.assertEqual(result['amount.missing'],1.)
        self.assertNotIn('query_only',result)


if __name__ == '__main__':
    unittest.main()
