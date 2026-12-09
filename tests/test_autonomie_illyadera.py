import datetime as dt
import unittest
from autonomie_illyadera import classify
NOW=dt.datetime(2026,12,8,18,tzinfo=dt.timezone.utc)
class AutonomieTests(unittest.TestCase):
    def row(self,conclusion,days=0,status='completed'):
        return {'created_at':(NOW-dt.timedelta(days=days)).isoformat(),'status':status,'conclusion':conclusion}
    def test_success_is_not_publication(self):
        r=classify([self.row('success')],NOW,2)
        self.assertEqual(r['etat'],'EXECUTION_REUSSIE_NON_PREUVE_DIFFUSION')
        self.assertFalse(r['publication_confirmee'])
    def test_failure_overrides_previous_success(self):
        self.assertEqual(classify([self.row('success',1),self.row('failure')],NOW,2)['etat'],'INCIDENT_EXECUTION')
    def test_skipped_does_not_mask_missing_schedule(self):
        self.assertEqual(classify([self.row('skipped')],NOW,2)['etat'],'AUCUNE_EXECUTION_OBSERVEE')
    def test_old_execution_is_not_current(self):
        self.assertEqual(classify([self.row('success',3)],NOW,2)['etat'],'DECLENCHEMENT_TROP_ANCIEN')
    def test_pending_is_distinct(self):
        self.assertEqual(classify([self.row(None,status='queued')],NOW,2)['etat'],'EN_COURS')
