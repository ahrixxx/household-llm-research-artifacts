import json
import tempfile
import unittest
from pathlib import Path
from copy import deepcopy
from phase2_benchmark590_runner_20261119 import Worker,ROOT
from phase2_benchmark590_pairs_20261119 import metric_rows,summarize,llm,paired_row,aggregate,IntegrityError
from phase2_integrated_v24.store import RecordStore

class PairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker=Worker()
        path=next((ROOT/'outputs/phase2_benchmark590_new4_20261119/run/households').glob('*/result.json'))
        body=json.loads(path.read_text())['body'];cls.rid=body['record_id']
        cls.records=body['data']['replay']['records'];cls.env=cls.worker.environment(cls.rid)

    def fixture(self,n=24,old=False):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        ns=dict(household=self.rid,condition='C',repeat=1);store=RecordStore(temp.name,ns)
        contract=self.env.contract()
        if old:contract['version']='old_v10'
        store.put('config','run',0,dict(environment=contract,model={'synthetic_test_only':True}))
        store.put('state','initial',0,self.env.initial_state())
        for i,row in enumerate(self.records[:n],1):
            key=f'm{i:03d}';store.put('event',key+'_environment',i,dict(observed=row['observation']))
            store.put('state',key+'_open',i,row['opened']);store.put('execution',key,i,row['settlement'])
            store.put('state',key+'_close',i,row['settlement']['closing_state'])
        return dict(namespace=ns,records_root=temp.name),store

    def test_matching_live_store_schema_and_zero_difference(self):
        entry,_=self.fixture();status,rows,_=llm(entry,self.rid,self.worker)
        self.assertEqual(status,'COMPLETE');br=metric_rows(self.records)
        pair,_=paired_row(self.rid,'COMPLETE',br,status,rows)
        self.assertTrue(pair['complete_pair']);self.assertTrue(all(v==0 for v in pair['delta_llm_minus_benchmark24'].values()))
        self.assertIsNone(aggregate([pair])['complete_pair_differences']['consumption14_nominal_krw']['sample_sd'])

    def test_partial_failure_common_period_not_24_zero_fill(self):
        entry,store=self.fixture(6);store.put('failure','interrupted',7,dict(reason='synthetic'))
        status,rows,_=llm(entry,self.rid,self.worker)
        self.assertEqual(status,'PARTIAL_WITH_FAILURE')
        pair,monthly=paired_row(self.rid,'COMPLETE',metric_rows(self.records),status,rows)
        self.assertEqual(len(monthly),6);self.assertIsNone(pair['llm24']);self.assertIsNone(pair['delta_llm_minus_benchmark24'])
        self.assertEqual(pair['common_llm']['months'],6)

    def test_old_version_and_corruption_rejected(self):
        entry,_=self.fixture(old=True);self.assertEqual(llm(entry,self.rid,self.worker)[0],'INCOMPATIBLE')
        entry,store=self.fixture();p=store.path('execution','m001');v=json.loads(p.read_text());v['data']['etf_value_krw']+=1;p.write_text(json.dumps(v))
        with self.assertRaises(IntegrityError):llm(entry,self.rid,self.worker)

    def test_missing_failed_not_computed_distinct(self):
        rows=[paired_row(str(i),bs,[],'MISSING',[])[0] for i,bs in enumerate(['FAILED','NOT_COMPUTED','SOLVER_CHECKPOINT'])]
        report=aggregate(rows);self.assertEqual(report['complete_pairs'],0);self.assertEqual(len(report['benchmark_status_counts']),3)
        self.assertEqual(report['complete_pair_differences'],{})
        self.assertTrue(all(r['benchmark24'] is None for r in rows))

    def test_price_stock_flow_and_components(self):
        rows=metric_rows(self.records);total=summarize(rows)
        self.assertEqual(total['financial_assets_end_krw'],rows[-1]['financial_assets_end_krw'])
        self.assertAlmostEqual(total['consumption14_real2023_krw'],sum(r['consumption14_nominal_krw'] for r in rows[:12])+sum(r['consumption14_nominal_krw'] for r in rows[12:])*111.59/114.18)
        self.assertEqual(total['deposit_net_transfer_krw'],total['deposit_in_krw']-total['deposit_out_krw'])
        self.assertEqual(total['deposit_out_krw'],total['automatic_withdrawal_krw']+total['voluntary_withdrawal_krw'])

if __name__=='__main__':unittest.main(verbosity=2)
