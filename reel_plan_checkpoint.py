"""Revalidate a previous director output against the current documentary dossier."""
import argparse,json
from pathlib import Path
from reel_creative_v2 import validate_plan,load_briefs
from reel_manual import need
def main():
    a=argparse.ArgumentParser();a.add_argument('--plan',type=Path,required=True);x=a.parse_args()
    data=json.loads(x.plan.read_text())
    brief=next(b for b,_ in load_briefs() if b['fact_id']==data['brief']['fact_id'])
    need(brief==data['brief'] and data.get('director')=='staged_v3','Dossier ou directeur incompatible')
    need(data['critique']['decision']=='PROCEED' and not data['critique']['defects'],'Critique non résolue')
    validate_plan(brief,data['plan'])
if __name__=='__main__':main()
