import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from build_phase1a_all_target_states_20261020 import classify

def member(school,progress,age=20):
 return {'age':age,'education_at_interview':{'school_level':school,'completion_status':progress},'residence':'동거','employment_status':'미취업자'}
def state(*members):return {'reported_household_size':len(members),'members':list(members)}
class Classification(unittest.TestCase):
 def test_graduate_not_current_student(self):
  c=classify(state(member('4년제 대학','졸업')))
  self.assertNotIn('대학 이상 재학',c['education_stages']);self.assertIn('재학생 없음(관측상태 기준)',c['education_stages'])
 def test_multiple_stages(self):
  c=classify(state(member('초등학교','재학중',10),member('4년제 대학','재학중')))
  self.assertTrue({'초등 재학','대학 이상 재학'}<=set(c['education_stages']))
 def test_unknown_not_absence(self):
  c=classify(state(member('미확인','미확인')))
  self.assertNotIn('재학생 없음(관측상태 기준)',c['education_stages']);self.assertIn('교육상태 일부 미확인',c['education_stages'])
 def test_leave_and_preschool_separate(self):
  c=classify(state(member('4년제 대학','휴학중'),member('미취학','해당 없음',4)))
  self.assertIn('휴학 가구원 있음',c['education_stages']);self.assertIn('미취학',c['education_stages']);self.assertNotIn('대학 이상 재학',c['education_stages'])
if __name__=='__main__':unittest.main()
