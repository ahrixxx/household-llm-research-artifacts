"""User-authorized eight-minute dispatch window; preserve peak billing and drain responses."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import json,threading,argparse,hashlib
import phase2_main50_recovery10_20261201 as recovery
import phase2_main50_paid_v2_20261130 as paid
launch=recovery.launch;OUT=recovery.LIVE/'eightminute_20261201'

def execute():
 auth=json.loads((OUT/'authorization.json').read_text());start=datetime.fromisoformat(auth['start_utc']);end=datetime.fromisoformat(auth['end_utc'])
 assert auth['user_approval']=='8분만 더 돌려' and (end-start).total_seconds()==480
 def window(now):return start<=now<end
 if not window(datetime.now(timezone.utc)):return 'EIGHT_MINUTE_WINDOW_ENDED_NO_CALL'
 original_control=launch.run.DispatchControl
 class TimedControl(original_control):
  def __init__(self):
   super().__init__();self.timer=threading.Timer(max(0,(end-datetime.now(timezone.utc)).total_seconds()),self.fail);self.timer.daemon=True;self.timer.start()
 launch.safe_offpeak=window;paid.safe_offpeak=window;launch.run.DispatchControl=TimedControl
 # Budget amount/settle and actual peak/offpeak rates are unchanged.
 return recovery.execute()

if __name__=='__main__':print(execute(),flush=True)
