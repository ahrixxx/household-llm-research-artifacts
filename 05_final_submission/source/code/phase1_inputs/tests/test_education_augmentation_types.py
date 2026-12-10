import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from augment_phase1a_education_development_20261020 import types

def row(s,p,t,q,g=1,h=2):
 def m(a,b,v):return {'member_index':1,'education_at_interview':{'school_level':a,'completion_status':b,'reported_grade':{'value':v}}}
 return {'states':{'2022':{'members':[m(s,p,g)]},'2023':{'members':[m(t,q,h)]}}}
class Types(unittest.TestCase):
 def test_completed_highschool_to_college_included(self):self.assertIn('college_entry',types(row('고등학교','졸업','4년제 대학','재학중')))
 def test_unobserved_not_entry(self):self.assertFalse(types(row('미확인','미확인','초등학교','재학중')))
 def test_leave_not_graduation(self):self.assertEqual(types(row('4년제 대학','재학중','4년제 대학','휴학중')),{'enrolled_to_leave'})
 def test_grade_only_when_enrolled(self):self.assertNotIn('within_school_grade_progression',types(row('초등학교','졸업','초등학교','졸업')))
 def test_return(self):self.assertEqual(types(row('4년제 대학','휴학중','4년제 대학','재학중')),{'leave_to_enrolled'})
if __name__=='__main__':unittest.main()
