import json
from datetime import datetime, timedelta
import unittest

from app import DEFAULT_TEXT, current
from grid_evidence.data import audit, perturb, read_demand
from grid_evidence.models import evaluate, features


class GridEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.series, _, _ = read_demand(DEFAULT_TEXT)
        cls.report = current('clean')

    def test_hour_ending_labels_keep_continuous_market_hours(self):
        text = 'Date,Hour,Market Demand,Ontario Demand\n2025-01-01,24,17000,15000\n2025-01-02,1,17100,15100\n'
        series, issues, rows = read_demand(text)
        self.assertEqual(list(series), [datetime(2025,1,1,23), datetime(2025,1,2,0)])
        self.assertEqual((len(issues), rows), (0,2))

    def test_negative_nonfinite_and_invalid_hours_are_quarantined(self):
        text = 'Date,Hour,Market Demand,Ontario Demand\n2025-01-01,1,18000,15000\n'
        text += '2025-01-01,2,18000,-4\n2025-01-01,3,18000,nan\n2025-01-01,25,18000,15000\n'
        series, issues, _ = read_demand(text)
        self.assertEqual(len(series),1)
        self.assertEqual(len(issues),3)

    def test_duplicate_normalized_headers_cannot_silently_replace_demand(self):
        text = ('Date,Hour,Ontario Demand, Ontario Demand\n'
                '2025-01-01,1,15000,19000\n')
        with self.assertRaisesRegex(ValueError, 'Duplicate normalized CSV columns'):
            read_demand(text)

    def test_conflicting_duplicates_remove_the_entire_hour(self):
        text = 'Date,Hour,Market Demand,Ontario Demand\n2025-01-01,1,18000,15000\n2025-01-01,1,18000,15100\n2025-01-01,2,18000,15200\n'
        series, issues, _ = read_demand(text)
        self.assertNotIn(datetime(2025,1,1), series)
        self.assertEqual(issues[0]['kind'],'conflicting_duplicate')

    def test_identical_duplicate_is_collapsed_and_explained(self):
        text='Date,Hour,Market Demand,Ontario Demand\n2025-01-01,1,18000,15000\n2025-01-01,1,18000,15000\n'
        series, issues, _=read_demand(text)
        self.assertEqual(len(series),1)
        self.assertEqual(issues[0]['kind'],'identical_duplicate')

    def test_public_snapshot_has_complete_recent_history(self):
        quality=self.report['quality']
        self.assertTrue(quality['ready'])
        self.assertEqual(quality['missing_recent'],0)
        self.assertEqual(quality['valid_hours'],8759)
        self.assertLess(quality['coverage_pct'],100)
        self.assertIn('2025-05-01 HE01',[i['hour'] for i in quality['issues']])

    def test_each_fault_blocks_release(self):
        for scenario in ['missing_hours','conflicting_duplicate','delayed_feed','invalid_reading']:
            with self.subTest(scenario=scenario):
                result=current(scenario)
                self.assertFalse(result['quality']['ready'])
                self.assertIsNone(result['evaluation'])
        self.assertEqual(current('delayed_feed')['quality']['feed_lag_hours'],12)

    def test_stress_test_does_not_change_the_original(self):
        original=DEFAULT_TEXT
        self.assertNotEqual(perturb(original,'missing_hours'),original)
        self.assertEqual(DEFAULT_TEXT,original)

    def test_future_readings_cannot_change_current_features(self):
        point=datetime(2025,10,1)
        before=features(point,self.series)
        changed=dict(self.series)
        changed[point+timedelta(hours=5)]=99000
        changed[point]=99000
        self.assertEqual(before,features(point,changed))

    def test_selection_does_not_read_test_labels(self):
        original=self.report['evaluation']
        start=datetime.fromisoformat(original['split']['test_start'])
        changed={t:(y+3000 if t>=start+timedelta(days=1) else y) for t,y in self.series.items()}
        result=evaluate(changed)
        self.assertEqual(result['selected'],original['selected'])
        self.assertEqual(result['ridge_alpha'],original['ridge_alpha'])
        self.assertEqual([r['predicted_mw'] for r in result['test_rows'][:24]],
                         [r['predicted_mw'] for r in original['test_rows'][:24]])

    def test_selection_calibration_and_test_are_disjoint(self):
        evaluation=self.report['evaluation']; split=evaluation['split']
        self.assertLess(split['selection_start'],split['calibration_start'])
        self.assertLess(split['calibration_start'],split['test_start'])
        self.assertEqual(split['selection_rows'],168)
        self.assertEqual(split['calibration_rows'],168)
        self.assertEqual(split['test_rows'],336)
        self.assertEqual(len(evaluation['forecast']),24)
        json.dumps(self.report,allow_nan=False)


if __name__=='__main__':
    unittest.main()

class ForecastInputs(unittest.TestCase):
    def test_lag_gap_blocks_an_otherwise_complete_feed(self):
        series,issues,n=read_demand(DEFAULT_TEXT)
        end=max(series)+timedelta(hours=1)
        del series[end-timedelta(days=7)]
        self.assertFalse(audit(series,issues,n,end)['ready'])
