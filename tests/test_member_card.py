import copy
import json
from pathlib import Path
import unittest

from dealpilot_algorithm.purchase import offer_ledger, purchase_report
from dealpilot_algorithm.offer_identity import deduplicate_offers


class MemberCardTests(unittest.TestCase):
    def fixture(self):
        return json.loads((Path(__file__).parent/'fixtures/member-card-5882-20261125.json').read_text())

    def coupons(self):
        return [row for row in self.fixture()['offers'] if row['kind'] == 'SHOP_COUPON']

    def test_actual_5882_same_saved_member_card_is_one_coupon_and_one_estimated_reward(self):
        fixture = self.fixture()
        before = copy.deepcopy(fixture)
        report = purchase_report(fixture)
        self.assertEqual(len(report['offer_ledger']), 2)
        coupon = next(row for row in report['offer_ledger'] if row['kind'] == 'SHOP_COUPON')
        self.assertEqual((coupon['amount_minor'], coupon['threshold_minor']), (500, 501))
        self.assertEqual(coupon['application_basis'], 'unconfirmed')
        self.assertEqual(coupon['scope'], 'SHOP')
        self.assertFalse(coupon.get('scope_conflict'))
        self.assertEqual(len(coupon['source_variants']), 2)
        self.assertEqual({row['stacking'] for row in coupon['source_variants']}, {'EXCLUSIVE', 'UNKNOWN'})
        self.assertEqual(len(coupon['evidence_regions']), 2)
        self.assertIn('入会后可亨', coupon['display']['terms'])
        self.assertEqual(len(report['opportunities']), 1)
        self.assertEqual(report['opportunities'][0]['id'], coupon['fact_id'])
        self.assertEqual(len(report['benefits']), 1)
        reward = report['benefits'][0]['reward']
        self.assertEqual((reward['quantity'], reward['program'], reward['quantity_basis']), (999, '天猫积分', 'estimated'))
        self.assertEqual(reward['status'], 'conditional')
        self.assertEqual(len(reward['evidence_refs']), 2)
        self.assertIsNone(report['baseline']['amount_minor'])
        self.assertEqual(report['baseline']['status'], 'pending')
        self.assertEqual(fixture, before)
        self.assertEqual(report['offer_ledger'], deduplicate_offers(report['offer_ledger']))

    def test_same_value_needs_same_image_overlapping_region_identity_and_membership(self):
        changes = [dict(evidence_ref='other'), dict(evidence_bounds=[70,2000,1211,2200]), dict(evidence_bounds=[0,0,1220,2600]),
                   dict(coordinate_space='normalized'), dict(evidence_bounds=None), dict(scope='PLATFORM'),
                   dict(state='CLAIMABLE'), dict(verification='image_observed'), dict(shop='other'),
                   dict(product='other'), dict(offer_id='other'), dict(threshold_minor=502),
                   dict(amount_minor=501), dict(stacking='STACKABLE'), dict(available=False),
                   dict(condition='仅限新会员'), dict(source_fragments=[])]
        for change in changes:
            rows = self.coupons()
            rows[1].update(change)
            count = len(offer_ledger(rows))
            self.assertEqual(count, 1 if change.get('verification') == 'image_observed' else 2, change)

    def test_different_raw_amount_limit_expiry_or_qualification_is_not_a_match(self):
        for old,new in [('¥5','¥6'), ('限领1张','限领2张'), ('入会后可亨','非会员可享'),
                        ('满5.01可用','满5.02可用')]:
            rows = self.coupons()
            for key in ('text', 'source_text', 'condition'):
                rows[1][key] = rows[1][key].replace(old,new)
            rows[1]['source_fragments'] = [part.replace(old,new) for part in rows[1]['source_fragments']]
            self.assertEqual(len(offer_ledger(rows)), 2, (old,new))
        rows = self.coupons()
        rows[1]['condition'] += '；有效期至2026.12.31'
        self.assertEqual(len(offer_ledger(rows)), 2)

    def test_identical_model_names_cannot_bypass_card_provenance_or_expired_state(self):
        for change in [dict(evidence_ref='other'), dict(evidence_bounds=[70,2200,1199,2400]),
                       dict(state='EXPIRED'), dict(state='SOLD_OUT')]:
            rows = self.coupons()
            rows[1].update(label=rows[0]['label'], type=rows[0]['type'], **change)
            self.assertEqual(len(offer_ledger(rows)), 2, change)

    def test_state_conflict_keeps_originals_and_never_claims_applied_discount(self):
        rows = self.coupons()
        rows[1].update(application='applied', applied_in='cart')
        row = offer_ledger(rows)[0]
        self.assertEqual(row['application_basis'], 'unconfirmed')
        self.assertTrue(row['application_conflict'])
        self.assertEqual({v['application'] for v in row['source_variants']}, {'conditional','applied'})


if __name__ == '__main__':
    unittest.main()
