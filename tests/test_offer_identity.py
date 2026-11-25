import copy
import json
from pathlib import Path
import unittest

from dealpilot_algorithm.purchase import offer_ledger, purchase_report
from dealpilot_algorithm.offer_identity import deduplicate_offers


class OfferIdentityTests(unittest.TestCase):
    def fixture(self):
        return json.loads((Path(__file__).parent/'fixtures/offer-repeat-20261125.json').read_text())

    def coupon(self, **changes):
        return {**self.fixture()['offers'][0], **changes}

    def summary(self, **changes):
        text = '店铺优惠券满100减20元'
        return self.coupon(text=text, source_text=text, condition='满100可用', source_fragments=[],
                           evidence_ref='summary', evidence_refs=['summary'], evidence_bounds=[0,10,100,40], **changes)

    def test_real_task_has_one_fact_and_six_distinct_gaps_instead_of_ten_repeats(self):
        report = purchase_report(self.fixture())
        self.assertEqual(len(report['offer_ledger']), 1)
        row = report['offer_ledger'][0]
        self.assertEqual(report['opportunities'][0]['id'], row['fact_id'])
        self.assertEqual(row['display'], {'title':'满100减20元店铺优惠券', 'terms':[
            '不可叠加使用','限领1张','有效期至2026.1231 23:59','满100可用']})
        self.assertEqual(len(report['missing_information']), 6)
        threshold = next(g for g in report['missing_information'] if g['source_text']=='满100可用')
        self.assertEqual(threshold['evidence_refs'], ['offer-frame-a','offer-frame-b'])

    def test_summary_and_full_detail_merge_sources_and_keep_full_verified_terms(self):
        detailed, summary = self.coupon(), self.summary()
        rows = offer_ledger([summary, detailed, copy.deepcopy(detailed)])
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['condition'], detailed['condition'])
        self.assertEqual(row['evidence_refs'], ['offer-frame-a','summary'])
        self.assertEqual(len(row['source_variants']), 2)
        self.assertEqual(len(row['evidence_regions']), 2)
        self.assertEqual(rows, deduplicate_offers(rows))
        self.assertEqual(row['fact_id'], offer_ledger([detailed,summary])[0]['fact_id'])

    def test_same_cash_amount_does_not_merge_different_scope_threshold_or_identity(self):
        for difference in [{'threshold_minor':20000}, {'scope':'PLATFORM'}, {'shop':'另一店铺'},
                           {'product':'另一商品'}, {'offer_id':'coupon-b'}]:
            base = self.coupon(offer_id='coupon-a',shop='店铺A',product='商品A')
            self.assertEqual(len(offer_ledger([base,{**base,**difference}])),2,difference)

    def test_same_cash_amount_keeps_different_expiry_membership_and_stacking_terms(self):
        for a,b in [('仅新用户','仅老用户'),('会员专享','非会员专享'),('可叠加使用','不可叠加使用'),
                    ('有效期至2026.12.31','有效期至2026.12.30'),
                    ('有效期至2026.1.23','有效期至2026.12.3'),('限重1.5kg','限重15kg')]:
            left=self.summary();right=self.summary()
            for row,condition in [(left,a),(right,b)]:
                row.update(condition=condition,text=row['text']+'；'+condition,source_text=row['text']+'；'+condition)
            self.assertEqual(len(offer_ledger([left,right])),2,(a,b))

    def test_every_threshold_and_once_threshold_remain_distinct(self):
        a=self.summary();b=self.summary()
        a.update(text='每满100减20元店铺优惠券',source_text='每满100减20元店铺优惠券',condition='每满100减20')
        self.assertEqual(len(offer_ledger([a,b])),2)

    def test_raw_thresholds_prevent_merge_when_structured_threshold_is_missing(self):
        for left_condition,right_condition in [('满100可用','满200可用'),('无使用门槛','满100可用')]:
            rows=[]
            for index,condition in enumerate([left_condition,right_condition]):
                text='店铺优惠券20元；'+condition
                rows.append(self.coupon(text=text,source_text=text,condition=condition,
                    threshold_minor=None,source_fragments=[],evidence_ref=str(index)))
            self.assertEqual(len(offer_ledger(rows)),2,(left_condition,right_condition))
        same=self.summary(threshold_minor=None)
        self.assertEqual(len(offer_ledger([same,self.coupon()])),1)

    def test_ambiguous_short_summary_does_not_bridge_two_incompatible_coupons(self):
        a=self.coupon();b=self.coupon()
        b.update(condition=b['condition'].replace('2026.1231','2026.1230'),
                 source_text=b['source_text'].replace('2026.1231','2026.1230'),
                 text=b['text'].replace('2026.1231','2026.1230'),
                 source_fragments=[s.replace('2026.1231','2026.1230') for s in b['source_fragments']])
        self.assertEqual(len(offer_ledger([self.summary(),a,b])),3)

    def test_nonverified_cash_candidate_cannot_join_a_verified_fact(self):
        bad=self.summary(verification='image_observed')
        rows=offer_ledger([self.coupon(),bad])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['evidence_refs'],['offer-frame-a'])

    def test_points_summary_and_detail_merge_without_cash_or_credit_upgrade(self):
        detail='京东购物返京豆，订单完成后最高可返539京豆。特殊渠道订单不参与，以订单实际返豆为准。'
        rows=[{'text':'最高返539京豆','kind':'COINS','verification':'image_verified','evidence_ref':'short'},
              {'text':detail,'kind':'COINS','condition':'订单完成后，以订单实际返豆为准，特殊渠道订单不参与',
               'verification':'image_verified','evidence_ref':'full'}]
        report=purchase_report({'offers':rows,'cart_frame_ref':'cart','cart':{'target_total_minor':1078800}},quote_verified=True)
        self.assertEqual(len(report['benefits']),1)
        row=report['benefits'][0]
        self.assertEqual(row['evidence_refs'],['full','short'])
        self.assertEqual(row['reward']['evidence_refs'],['full','short'])
        self.assertEqual(row['reward']['status'],'conditional')
        self.assertIsNone(row['amount_minor'])
        self.assertEqual(report['baseline']['amount_minor'],1078800)

    def test_points_with_other_units_quantity_or_basis_remain_distinct(self):
        rows=[{'text':text,'kind':'COINS','verification':'image_verified','evidence_ref':str(i)}
              for i,text in enumerate(['最高返539京豆','最高返539积分','最高返540京豆','预计可得539京豆'])]
        self.assertEqual(len(offer_ledger(rows)),4)

    def test_conflicting_applied_state_is_not_promoted_by_merge(self):
        detail=self.coupon(application='applied',applied_in='cart',state='AUTO_APPLIED')
        row=offer_ledger([self.summary(),detail])[0]
        self.assertEqual(row['application_basis'],'unconfirmed')
        self.assertTrue(row['application_conflict'])
        self.assertEqual(len(row['source_variants']),2)

    def test_checkout_condition_passes_through_without_proving_coupon_claim(self):
        report=purchase_report({'cart_frame_ref':'cart','cart':{'target_total_minor':8000,
            'checkout_label':'领券结算(1)','checkout_condition':'领取状态以平台实际操作结果为准。'},
            'offers':[self.coupon()]},quote_verified=True)
        self.assertEqual(report['baseline']['checkout_label'],'领券结算(1)')
        self.assertEqual(report['baseline']['amount_minor'],8000)
        self.assertEqual(report['offer_ledger'][0]['claim_status'],'claimable')
        self.assertEqual(report['offer_ledger'][0]['application_basis'],'unconfirmed')


if __name__=='__main__':unittest.main()
