import copy
import json
from pathlib import Path
import unittest

from dealpilot_algorithm.purchase import offer_ledger, purchase_report


class OfferNoticeTests(unittest.TestCase):
    def fixture(self):
        return json.loads((Path(__file__).parent/'fixtures/offer-notices-058-20261125.json').read_text())

    def test_actual_058_coupon_scope_disagreement_is_one_fact_with_both_sources(self):
        report = purchase_report(self.fixture())
        self.assertEqual(len(report['offer_ledger']), 1)
        row = report['offer_ledger'][0]
        self.assertEqual(row['scope'], 'UNKNOWN')
        self.assertEqual(row['scope_variants'], ['ITEM', 'SHOP'])
        self.assertTrue(row['scope_conflict'])
        self.assertEqual(len(row['evidence_refs']), 2)
        self.assertEqual(row['amount_minor'], 50000)
        self.assertEqual(row['threshold_minor'], 800000)
        self.assertEqual(row['application_basis'], 'unconfirmed')
        self.assertFalse(report['benefits'])

    def test_equal_price_different_qualification_or_explicit_scope_never_merges(self):
        for old, new in [('限领3张', '限领1张'), ('2026.12.02', '2026.12.03'),
                         ('满8000可用', '满8000可用，仅限指定商品')]:
            fixture = self.fixture()
            row = fixture['offers'][1]
            for key in ('text', 'source_text', 'condition'):
                row[key] = row[key].replace(old, new)
            row['source_fragments'] = [value.replace(old, new) for value in row['source_fragments']]
            self.assertEqual(len(purchase_report(fixture)['offer_ledger']), 2)
        fixture = self.fixture()
        for row in fixture['offers']:
            row['source_fragments'] = []
        self.assertEqual(len(purchase_report(fixture)['offer_ledger']), 2)

    def test_actual_small_print_is_scoped_rule_not_reward_or_cash(self):
        fixture = self.fixture()
        fixture.update(cart_frame_ref='cart', cart={'target_total_minor':1099940})
        report = purchase_report(fixture, quote_verified=True)
        self.assertEqual(len(report['offer_rules']), 2)
        by_kind = {row['kind']: row for row in report['offer_rules']}
        exclusive = by_kind['non_stackable']
        self.assertEqual(exclusive['scope'], 'section')
        self.assertEqual(exclusive['scope_label'], '店铺优惠')
        self.assertEqual(exclusive['applies_to_text'], '以下优惠')
        self.assertEqual(len(exclusive['evidence_refs']), 2)
        self.assertEqual(by_kind['included_benefits']['scope'], 'display_price')
        self.assertIn('淘金币', by_kind['included_benefits']['source_text'])
        self.assertFalse(report['benefits'])
        self.assertEqual(report['baseline']['amount_minor'], 1099940)

    def test_old_verified_coupon_can_expose_its_rule_without_new_ocr(self):
        fixture = self.fixture()
        fixture.pop('offer_rules')
        rules = purchase_report(fixture)['offer_rules']
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]['kind'], 'non_stackable')
        self.assertEqual(rules[0]['scope'], 'section')
        self.assertEqual(len(rules[0]['evidence_refs']), 2)

    def test_rule_needs_actual_image_provenance_and_never_widens_scope(self):
        rule = self.fixture()['offer_rules'][0]
        for change in [{'evidence_ref': '', 'evidence_refs': []}, {'evidence_bounds': [2, 1, 0, 3]},
                       {'verification': 'candidate'}, {'evidence_origin': 'model'},
                       {'evidence_binding': 'unbound'}, {'kind': 'eligibility'}]:
            report = purchase_report({'offer_rules': [{**rule, **change}]})
            self.assertFalse(report['offer_rules'])
        rule.update(scope='platform', applies_to_text='整个平台全部优惠')
        kept = purchase_report({'offer_rules': [rule]})['offer_rules'][0]
        self.assertEqual(kept['scope'], 'section')
        self.assertEqual(kept['applies_to_text'], '以下优惠')

    def observed(self, text, quantity=None, unit=None, binding='ocr_reward_region'):
        return {'text': text, 'source_text': text, 'condition': text, 'kind': 'COINS',
                'verification': 'image_observed', 'evidence_origin': 'saved_image_ocr',
                'evidence_binding': binding, 'evidence_ref': 'saved', 'evidence_refs': ['saved'],
                'evidence_bounds': [20, 40, 700, 90],
                'observed_reward': {'quantity': quantity, 'unit': unit}}

    def test_estimated_and_explicit_tmall_units_survive_bound_observation(self):
        for text, quantity, unit in [('天猫积分购买预估可得1299积分', 1299, '积分'),
                                     ('购买预计可得1,299天猫积分', 1299, '天猫积分'),
                                     ('预计可得29淘金币', 29, '淘金币')]:
            row = offer_ledger([self.observed(text, quantity, unit)])[0]
            self.assertEqual(row['benefit_type'], 'points')
            self.assertEqual((row['reward']['quantity'], row['reward']['unit']), (quantity, unit))
            self.assertEqual(row['reward']['direction'], 'earned')
            self.assertEqual(row['reward']['status'], 'conditional')
            self.assertIsNone(row['amount_minor'])
        row = offer_ledger([self.observed('天猫积分购买预估可得1299积分', 1299, '积分')])[0]
        self.assertEqual(row['reward']['program'], '天猫积分')

    def test_coin_redemption_is_not_earned_and_never_changes_cart_total(self):
        for text, quantity in [('使用100淘金币可抵扣1元', 100), ('淘金币最高可抵扣3%', None), ('可抵扣200淘金币', 200)]:
            report = purchase_report({'offers': [self.observed(text, binding='ocr_benefit_region')],
                                      'cart_frame_ref': 'cart', 'cart': {'target_total_minor': 20000}}, quote_verified=True)
            row = report['benefits'][0]
            self.assertEqual(row['benefit_type'], 'coin_redemption')
            self.assertEqual(row['reward']['direction'], 'redemption')
            self.assertEqual(row['reward']['quantity'], quantity)
            self.assertEqual(row['reward']['status'], 'conditional')
            self.assertIsNone(row['reward']['cash_equivalent_minor'])
            self.assertIsNone(row['amount_minor'])
            self.assertFalse(report['opportunities'])
            self.assertEqual(report['baseline']['amount_minor'], 20000)

    def test_backend_accepted_notice_variants_reach_scoped_rules(self):
        template = self.fixture()['offer_rules'][0]
        for text, kind in [('以下优惠不能叠加使用', 'non_stackable'), ('以上优惠仅供参考', 'price_estimate'),
                           ('以上仅为初步预估，不代表最终价格，点击查看规则', 'price_estimate')]:
            rule = {**template, 'source_text': text, 'kind': kind}
            report = purchase_report({'offer_rules': [rule], 'cart_frame_ref': 'cart',
                                      'cart': {'target_total_minor': 20000}}, quote_verified=True)
            self.assertEqual(len(report['offer_rules']), 1)
            self.assertEqual(report['offer_rules'][0]['source_text'], text)
            self.assertEqual(report['offer_rules'][0]['kind'], kind)
            self.assertEqual(report['offer_rules'][0]['evidence_refs'], rule['evidence_refs'])
            self.assertFalse(report['offer_ledger'])
            self.assertFalse(report['benefits'])
            self.assertEqual(report['baseline']['amount_minor'], 20000)

    def test_composition_cash_and_account_balance_do_not_become_observed_rewards(self):
        for text in ['立减100元', '账户余额100淘金币', '预计可得12.5积分', '可抵扣12.5淘金币', '不可抵扣200淘金币',
                     '当前券后价已计入消费券、红包、淘金币等权益', '淘金币相关说明']:
            self.assertFalse(offer_ledger([self.observed(text, binding='ocr_benefit_region')]))
        notice = self.fixture()['offer_rules'][1]['source_text']
        self.assertFalse(offer_ledger([{'text': notice, 'kind': 'COINS', 'verification': 'image_verified',
                                       'evidence_ref': 'saved'}]))


if __name__ == '__main__':
    unittest.main()
