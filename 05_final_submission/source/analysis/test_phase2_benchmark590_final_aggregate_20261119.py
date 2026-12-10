import json
import tempfile
import unittest
from pathlib import Path
from copy import deepcopy
from phase2_benchmark590_final_aggregate_20261119 import INDEX,RUN,validate_index,load_result,IntegrityError

class FinalIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index=json.loads(INDEX.read_text())
        cls.population=[r['record_id'] for r in cls.index]
        cls.recovered={r['record_id'] for r in cls.index if r['origin']=='RECOVERY_TWO'}
        cls.manifest=json.loads((RUN/'manifest_private.json').read_text())

    def test_exact_once_and_two_source_formats(self):
        validate_index(self.index,self.population,self.recovered)
        for origin in ['ORIGINAL_588','RECOVERY_TWO']:
            entry=next(r for r in self.index if r['origin']==origin)
            self.assertEqual(len(load_result(entry,self.manifest)['replay']['records']),24)

    def test_duplicate_missing_wrong_recovery_rejected(self):
        bad=deepcopy(self.index);bad[-1]=bad[0]
        for rows in [bad,self.index[:-1]]:
            with self.assertRaises(IntegrityError):validate_index(rows,self.population,self.recovered)
        with self.assertRaises(IntegrityError):validate_index(self.index,self.population,set())

    def test_wrong_source_selector_rejected(self):
        bad=deepcopy(self.index);bad[0]['result_selector']='wrong'
        with self.assertRaises(IntegrityError):validate_index(bad,self.population,self.recovered)

    def test_modified_recovery_and_wrong_identity_rejected(self):
        entry=deepcopy(next(r for r in self.index if r['origin']=='RECOVERY_TWO'))
        wrong=deepcopy(entry);wrong['record_id']='not_the_same_household'
        with self.assertRaises(IntegrityError):load_result(wrong,self.manifest)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'changed.json';p.write_text(Path(entry['path']).read_text()+' ')
            entry['path']=str(p)
            with self.assertRaises(IntegrityError):load_result(entry,self.manifest)

if __name__=='__main__':unittest.main(verbosity=2)
