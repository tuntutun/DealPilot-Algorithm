import json
from pathlib import Path
import unittest

from dealpilot_algorithm.purchase import purchase_report
from dealpilot_algorithm.offer_capture import TABS


class OfferCaptureTests(unittest.TestCase):
    def current(self):
        route = '商品优惠明细'
        evidence = [{'ref': 'frame-'+str(i), 'route': route+' / '+name, 'scope': 'detail',
                     'tab': name, 'tab_selection_verified': True} for i, name in enumerate(TABS)]
        return {'platform': 'JD', 'offer_evidence': evidence, 'offer_coverage': 'complete',
                'offer_tab_coverage': {route: {'expected': list(TABS), 'visited': list(TABS),
                    'completed': list(TABS), 'evidence_refs': {name: [evidence[i]['ref']] for i, name in enumerate(TABS)}}}}

    def test_actual_old_jd_complete_flag_does_not_prove_applied_tab_was_saved(self):
        target = json.loads((Path(__file__).parent/'fixtures/jd-old-tab-capture-20261125.json').read_text())
        capture = purchase_report(target)['offer_capture']
        self.assertEqual(target['offer_coverage'], 'complete')
        self.assertEqual(capture['status'], 'unverified')
        self.assertEqual(capture['reason'], '未保留逐页签核验记录')
        self.assertTrue(all(row['status'] == 'unverified' and not row['evidence_refs'] for row in capture['tabs']))

    def test_completed_tabs_require_saved_selected_frame_for_each_tab(self):
        capture = purchase_report(self.current())['offer_capture']
        self.assertEqual(capture['status'], 'complete')
        self.assertEqual([row['name'] for row in capture['tabs']], list(TABS))
        self.assertTrue(all(row['status'] == 'saved' and row['completed'] for row in capture['tabs']))

    def test_wrong_tab_route_reference_or_selection_never_proves_capture(self):
        for change in [{'tab_selection_verified': False}, {'tab': '可再享优惠'},
                       {'route': '其他页面 / 已享受优惠'}, {'ref': 'not-listed'}, {'scope': 'cart:old'}]:
            target = self.current()
            target['offer_evidence'][0].update(change)
            capture = purchase_report(target)['offer_capture']
            self.assertEqual(capture['status'], 'partial')
            self.assertEqual(capture['tabs'][0]['status'], 'unverified')
            self.assertFalse(capture['tabs'][0]['evidence_refs'])

    def test_saved_frame_is_distinct_from_completed_browsing_or_sent_tap(self):
        target = self.current()
        group = next(iter(target['offer_tab_coverage'].values()))
        group['completed'].remove('已享受优惠')
        capture = purchase_report(target)['offer_capture']
        self.assertEqual(capture['tabs'][0]['status'], 'saved')
        self.assertFalse(capture['tabs'][0]['completed'])
        self.assertEqual(capture['status'], 'partial')
        group['visited'].remove('已享受优惠')
        self.assertEqual(purchase_report(target)['offer_capture']['tabs'][0]['status'], 'unverified')

    def test_conflicting_tab_metadata_on_one_frame_is_not_evidence(self):
        target = self.current()
        target['offer_evidence'].append({**target['offer_evidence'][0], 'tab': '可再享优惠'})
        self.assertEqual(purchase_report(target)['offer_capture']['tabs'][0]['status'], 'unverified')

    def test_jd_contract_does_not_invent_tabs_for_taobao(self):
        target = self.current()
        target['platform'] = 'TAOBAO_FAMILY'
        self.assertIsNone(purchase_report(target)['offer_capture'])


if __name__ == '__main__':
    unittest.main()
