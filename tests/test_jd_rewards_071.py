"""Offline 071 identity regression using actual 070 saved offer readings.

The fixture retains one complete verified model reading, two truncated OCR
readings and a detail-strip reading. Synthetic cases below mutate those inputs;
they do not represent new captures, credited beans or Android validation.
"""
import copy
import itertools
import json
from pathlib import Path
import unittest

from dealpilot_algorithm.offer_identity import deduplicate_offers, display
from dealpilot_algorithm.purchase import offer_ledger, purchase_report


class JdRewardIdentity071Tests(unittest.TestCase):
    def fixture(self):
        return json.loads((Path(__file__).parent / 'fixtures/jd-rewards-070.json').read_text())

    def target(self):
        return self.fixture()['target']

    def rewards(self):
        return [row for row in self.target()['offers'] if row.get('kind') == 'COINS']

    def anchor(self):
        return next(row for row in self.rewards() if row['verification'] == 'image_verified')

    def observed(self, text='最高返1,000京豆', ref='synthetic-partial', quantity=1000, unit='京豆'):
        row = next(row for row in self.rewards() if row['verification'] == 'image_observed')
        row.update(text=text, source_text=text, condition=text, source_fragments=[text],
                   evidence_ref=ref, evidence_refs=[ref], observed_reward={'quantity': quantity, 'unit': unit})
        return row

    def ledger(self, rows):
        target = self.target()
        return offer_ledger(rows, target['platform'], target['detail_facts']['title'], target['detail_facts']['shop'])

    def report(self, rows):
        target = self.target()
        target['offers'] = rows
        return purchase_report(target, quote_verified=True)

    def test_real_four_readings_become_one_with_all_original_evidence(self):
        source = self.rewards()
        self.assertEqual(len(source), 4)
        merged, = self.report(source)['benefits']
        anchor = self.anchor()
        self.assertEqual(merged['source_text'], anchor['text'])
        self.assertEqual(merged['condition'], anchor['condition'])
        self.assertEqual(merged['verification'], 'image_verified')
        self.assertEqual(merged['checks'], [])
        self.assertEqual(merged['evidence_refs'], sorted({row['evidence_ref'] for row in source}))
        self.assertEqual(len(merged['evidence_refs']), 3)
        self.assertEqual(len(merged['source_variants']), 4)
        self.assertEqual({(v['evidence_ref'], v['text'], tuple(v['evidence_bounds']))
                          for v in merged['source_variants']},
                         {(v['evidence_ref'], v['text'], tuple(v['evidence_bounds'])) for v in source})
        self.assertEqual(len(merged['evidence_regions']), 4)
        reward = merged['reward']
        self.assertEqual((reward['quantity'], reward['unit'], reward['program'], reward['quantity_basis'],
                          reward['direction'], reward['status']),
                         (1000, '京豆', '京豆', 'up_to', 'earned', 'conditional'))
        self.assertEqual(reward['evidence_refs'], merged['evidence_refs'])
        self.assertIsNone(reward['cash_equivalent_minor'])
        self.assertIsNone(merged['amount_minor'])
        self.assertEqual(merged['application_basis'], 'not_cash')
        self.assertIn('特殊渠道订单不参与', merged['condition'])
        self.assertIn('以订单实际返豆为准', merged['condition'])
        self.assertIn('订单完成后最高可返1,000京豆', merged['display']['terms'])
        self.assertNotIn('订单完成后最高可返1', merged['display']['terms'])

    def test_display_preserves_multiple_thousands_groups_and_splits_prose_commas(self):
        text = '订单完成后最高可返1,000,000京豆,特殊渠道订单不参与购物返豆，以订单实际返豆为准。'
        shown = display({'label': '京豆奖励', 'source_text': text, 'condition': text})
        self.assertEqual(shown['terms'], ['订单完成后最高可返1,000,000京豆',
                                          '特殊渠道订单不参与购物返豆', '以订单实际返豆为准'])

    def test_all_real_offers_keep_the_saved_baseline_and_other_benefits(self):
        fixture = self.fixture()
        target = fixture['target']
        original = copy.deepcopy(target)
        result = purchase_report(target, quote_verified=True)
        self.assertEqual(result['baseline'], fixture['expected_baseline'])
        self.assertEqual(result['baseline']['amount_minor'], 2139900)
        others = [row for row in target['offers'] if row.get('kind') != 'COINS']
        other_report = self.report(others)
        self.assertEqual([row for row in result['offer_ledger'] if row.get('kind') != 'COINS'],
                         other_report['offer_ledger'])
        self.assertEqual(result['opportunities'], other_report['opportunities'])
        self.assertEqual(result['cart_promotions'], other_report['cart_promotions'])
        self.assertEqual(target, original)
        self.assertEqual(result['offer_ledger'], deduplicate_offers(result['offer_ledger']))

    def test_input_order_and_second_projection_do_not_change_the_result(self):
        expected = self.ledger(self.rewards())
        for rows in itertools.permutations(self.rewards()):
            self.assertEqual(self.ledger(list(rows)), expected)
        self.assertEqual(deduplicate_offers(expected), expected)

    def test_two_partial_observations_do_not_supply_a_complete_anchor(self):
        rows = [self.observed('最高返1,000京豆', 'partial-1'),
                self.observed('订单完成后最高返1,000京豆', 'partial-2')]
        result = self.ledger(rows)
        self.assertEqual(len(result), 2)
        self.assertTrue(all(row['verification'] == 'image_observed' for row in result))
        self.assertTrue(all(row['reward']['status'] == 'conditional' for row in result))

    def test_identical_partial_observation_can_only_deduplicate_its_evidence(self):
        rows = [self.observed(ref='partial-1'), self.observed(ref='partial-2')]
        merged, = self.ledger(rows)
        self.assertEqual(merged['verification'], 'image_observed')
        self.assertEqual(merged['evidence_refs'], ['partial-1', 'partial-2'])
        self.assertIn('needs_independent_confirmation', merged['checks'])

    def test_complete_but_observed_or_unchecked_verified_text_is_not_an_anchor(self):
        for verification, checks in [('image_observed', ['needs_independent_confirmation']),
                                     ('image_verified', ['needs_independent_confirmation'])]:
            anchor = self.anchor()
            anchor.update(verification=verification, checks=checks)
            if verification == 'image_observed':
                anchor.update(source_text=anchor['text'], condition=anchor['text'],
                              evidence_origin='saved_image_ocr', evidence_binding='ocr_reward_region',
                              observed_reward={'quantity': 1000, 'unit': '京豆'})
            with self.subTest(verification=verification):
                result = self.ledger([anchor, self.observed()])
                self.assertEqual(len(result), 2)

    def test_incomplete_verified_text_does_not_reconstruct_full_terms_from_variants(self):
        partial = self.observed('订单完成后最高返1,000京豆')
        partial.update(verification='image_verified', checks=[], source_variants=[self.anchor()])
        result = self.ledger([partial, self.observed(ref='other-partial')])
        self.assertEqual(len(result), 2)

    def test_short_summary_cannot_choose_between_two_complete_qualified_anchors(self):
        for first, second in [('仅限学生账户', '仅限教师账户'), ('', '仅限PLUS会员')]:
            anchors = []
            for ref, extra in [('full-a', first), ('full-b', second)]:
                row = self.anchor()
                if extra:
                    for field in ('text', 'source_text', 'condition'):
                        row[field] += extra + '。'
                    row['source_fragments'].append(extra)
                row.update(evidence_ref=ref, evidence_refs=[ref])
                anchors.append(row)
            with self.subTest(conditions=(first, second)):
                rows = [*anchors, self.observed()]
                for perm in itertools.permutations(rows):
                    result = self.ledger(list(perm))
                    self.assertEqual(len(result), 3)
                    self.assertTrue(any(row['verification'] == 'image_observed' and
                                        row['evidence_refs'] == ['synthetic-partial'] for row in result))

    def test_product_shop_platform_and_offer_identity_boundaries_are_preserved(self):
        for changes in [{'platform': 'TAOBAO_FAMILY'}, {'product': '其他规格商品'}, {'shop': '其他店铺'},
                        {'scope': 'SHOP'}, {'offer_id': 'different-reward'}]:
            anchor, partial = self.anchor(), self.observed()
            if 'offer_id' in changes:
                anchor['offer_id'] = 'complete-reward'
            partial.update(changes)
            with self.subTest(changes=changes):
                self.assertEqual(len(self.ledger([anchor, partial])), 2)
        for field in ('title',):
            target = self.target()
            target[field] = None
            target['detail_facts']['title'] = None
            target['offers'] = [self.anchor(), self.observed()]
            self.assertEqual(len(purchase_report(target)['benefits']), 2)

    def test_quantity_basis_unit_direction_and_status_differences_are_not_merged(self):
        for text, quantity, unit in [('最高返999京豆', 999, '京豆'),
                                     ('预计可得1000京豆', 1000, '京豆'),
                                     ('返1000京豆', 1000, '京豆'),
                                     ('最高返1000淘金币', 1000, '淘金币'),
                                     ('最高返1000积分', 1000, '积分'),
                                     ('已到账1000京豆', 1000, '京豆')]:
            with self.subTest(text=text):
                self.assertEqual(len(self.ledger([self.anchor(), self.observed(text, quantity=quantity, unit=unit)])), 2)
        redemption = self.anchor()
        text = '使用1000京豆可抵扣10元'
        redemption.update(text=text, source_text=text, condition=text, source_fragments=[text])
        result = self.ledger([self.anchor(), redemption])
        self.assertEqual(len(result), 2)
        self.assertEqual({row['reward']['direction'] for row in result}, {'earned', 'redemption'})

    def test_conditions_membership_channel_and_expiry_must_not_disappear(self):
        for term in ['仅限PLUS会员', '仅限新用户', '订单完成前', '特殊渠道订单参与购物返豆',
                     '特殊渠道订单不参与购物返豆，仅限学生', '不得与其他活动叠加',
                     '有效期至2026.1.23', '有效期至2026.12.3', '到账后30天有效']:
            for field in ('condition', 'source_fragments', 'source_variants'):
                partial = self.observed()
                if field == 'condition':
                    # Verified synthetic input avoids the separate OCR-admission equality gate.
                    partial.update(verification='image_verified', checks=[])
                    partial['condition'] += '；' + term
                elif field == 'source_fragments':
                    partial[field].append(term)
                else:
                    partial[field] = [{'condition': term, 'source_text': term}]
                with self.subTest(term=term, field=field):
                    self.assertEqual(len(self.ledger([self.anchor(), partial])), 2)

    def test_neighbor_coupon_is_not_a_license_to_strip_eligibility(self):
        for text in ['可再享:仅限PLUS会员 下单返9拆券 最高返1,000京豆',
                     '可再享:下单返9拆券 最高返1,000京豆 仅限新用户',
                     '可再享:下单返9拆券 非会员最高返1,000京豆',
                     '可再享:下单返9拆券 最高返1,000京豆，不参与返豆']:
            with self.subTest(text=text):
                self.assertEqual(len(self.ledger([self.anchor(), self.observed(text)])), 2)

    def test_unavailable_and_restricted_states_remain_distinct(self):
        for change in [{'available': False}, {'state': 'EXPIRED'}, {'state': 'SOLD_OUT'}, {'state': 'MEMBER_ONLY'}]:
            partial = self.observed()
            partial.update(change)
            with self.subTest(change=change):
                self.assertEqual(len(self.ledger([self.anchor(), partial])), 2)

    def test_nested_reward_conflicts_cannot_hide_behind_matching_top_level_values(self):
        anchor = self.ledger([self.anchor()])[0]
        original = self.ledger([self.observed()])[0]
        for changes in [{'quantity': 999}, {'quantity_basis': 'stated'}, {'unit': '积分'}, {'program': '其他积分'},
                        {'direction': 'redemption'}, {'status': 'credited'}, {'expiry_text': '有效期至2027-01-01'},
                        {'redemption_text': '1000京豆可抵扣10元'}]:
            partial = copy.deepcopy(original)
            partial['source_variants'].append({'reward': {**partial['reward'], **changes}})
            with self.subTest(changes=changes):
                self.assertEqual(len(deduplicate_offers([anchor, partial])), 2)

    def test_conflicting_nested_conditions_on_anchor_also_block_absorption(self):
        anchor = self.anchor()
        anchor['source_variants'] = [{'condition': '仅限PLUS会员', 'source_text': '仅限PLUS会员'}]
        self.assertEqual(len(self.ledger([anchor, self.observed()])), 2)


if __name__ == '__main__':
    unittest.main()
