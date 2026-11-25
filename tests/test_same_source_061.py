"""Minimal b9 OCR replay; names, task IDs and screenshot references are anonymized."""
import copy
import json
from pathlib import Path
import unittest

from dealpilot_algorithm.purchase import offer_ledger, purchase_report
from dealpilot_algorithm.offer_identity import deduplicate_offers


class SameSourceTests(unittest.TestCase):
    def fixture(self):
        return json.loads((Path(__file__).parent/'fixtures/offer-same-source-061.json').read_text())

    def pair(self, kind):
        rows=[row for row in self.fixture()['offers'] if row['kind']==kind]
        return rows[:2]

    def ledger(self, rows):
        return offer_ledger(rows, 'TAOBAO_FAMILY', '示例笔记本', '示例店铺')

    def test_actual_three_duplicates_become_one_each_without_cash_recalculation(self):
        report=purchase_report(self.fixture(),quote_verified=True)
        self.assertEqual(len(report['offer_ledger']),2)
        reward=report['benefits'][0]
        self.assertEqual(len(report['benefits']),1)
        self.assertEqual((reward['reward']['quantity'],reward['reward']['program']), (789,'天猫积分'))
        self.assertEqual(reward['reward']['status'],'conditional')
        self.assertEqual(reward['scope_variants'],['ITEM','PLATFORM'])
        self.assertTrue(reward['scope_conflict'])
        self.assertEqual(reward['evidence_refs'],['frame-collapsed','frame-scrolled'])
        cash=next(row for row in report['offer_ledger'] if row['benefit_type']=='cash_discount')
        self.assertEqual(cash['amount_minor'],30000)
        self.assertEqual(cash['application_basis'],'detail_display')
        self.assertEqual(len(cash['source_variants']),3)
        self.assertEqual(cash['evidence_refs'],['frame-expanded','frame-scrolled'])
        self.assertEqual(len(cash['evidence_regions']),2)
        self.assertEqual(len(report['offer_rules']),1)
        rule=report['offer_rules'][0]
        self.assertEqual(rule['evidence_refs'],['frame-collapsed','frame-expanded'])
        self.assertEqual(len(rule['source_variants']),2)
        self.assertEqual(len(rule['evidence_regions']),2)
        self.assertFalse(report['opportunities'])
        self.assertEqual(report['baseline']['amount_minor'],789900)
        self.assertEqual(report['offer_ledger'],deduplicate_offers(report['offer_ledger']))

    def test_direct_cards_keep_different_full_conditions_including_variants(self):
        for extra_a,extra_b in [('有效期至2026.1.23','有效期至2026.12.3'),('满100可用','满200可用'),
                                ('仅88VIP会员可用','仅普通会员可用'),('限1.5kg','限15kg'),
                                ('限1件','限2件'),('可叠加使用','不可叠加使用')]:
            for field in ('condition','source_fragments','source_variants'):
                a,b=self.pair('DIRECT_DISCOUNT')
                for row,term in ((a,extra_a),(b,extra_b)):
                    if field=='condition': row[field]+='；'+term
                    elif field=='source_fragments': row[field].append(term)
                    else: row[field]=[{'condition':term,'source_text':term}]
                self.assertEqual(len(self.ledger([a,b])),2,(field,extra_a,extra_b))

    def test_direct_expired_sold_out_member_or_unavailable_states_do_not_merge(self):
        for changes in ({'state':'EXPIRED'},{'state':'SOLD_OUT'},{'state':'MEMBER_ONLY'},
                        {'available':False},{'scope':'PLATFORM'},{'threshold_minor':10000}):
            a,b=self.pair('DIRECT_DISCOUNT');b.update(changes)
            rows=self.ledger([a,b])
            self.assertEqual(len(rows),2,changes)
            self.assertNotEqual(rows[0]['fact_id'],rows[1]['fact_id'],changes)

    def test_unresolved_summary_cannot_bridge_two_differently_qualified_cards(self):
        original=self.fixture()
        a,b=self.pair('DIRECT_DISCOUNT')
        a['condition']+='；仅88VIP会员可用'
        b['condition']+='；仅普通会员可用'
        summary=next(row for row in original['offers'] if row['text']=='超级立减300元')
        self.assertEqual(len(self.ledger([a,b,summary])),3)

    def test_name_amount_disagreement_is_not_an_identity_match(self):
        summary=next(row for row in self.fixture()['offers'] if row['text']=='超级立减300元')
        a,b=copy.deepcopy(summary),copy.deepcopy(summary)
        a['amount_minor']=b['amount_minor']=50000
        b['evidence_ref']='different-frame';b['evidence_refs']=['different-frame']
        self.assertEqual(len(self.ledger([a,b])),2)

    def test_explicit_conditional_conflict_is_not_promoted_to_applied(self):
        a,b=self.pair('DIRECT_DISCOUNT');a['application']='conditional'
        row=self.ledger([a,b])[0]
        self.assertEqual(row['application_basis'],'unconfirmed')
        self.assertTrue(row['application_conflict'])

    def test_source_variant_states_and_numeric_conflicts_are_not_discarded(self):
        for field,value in [('state','EXPIRED'),('state','MEMBER_ONLY'),('available',False),
                            ('amount_minor',50000),('threshold_minor',10000)]:
            a,b=self.pair('DIRECT_DISCOUNT')
            a['source_variants']=[{field:value}]
            self.assertEqual(len(self.ledger([a,b])),2,(field,value))
        a,b=self.pair('DIRECT_DISCOUNT')
        a['source_variants']=[{'application':'conditional','source_text':a['source_text']}]
        row=self.ledger([a,b])[0]
        self.assertEqual(row['application_basis'],'unconfirmed')
        self.assertTrue(row['application_conflict'])

    def test_tmall_other_quantity_program_scope_and_qualifications_remain_distinct(self):
        for changes in ({'scope':'SHOP'},{'available':False},{'stacking':'EXCLUSIVE'},{'state':'EXPIRED'}):
            a,b=self.pair('COINS');b.update(changes)
            self.assertEqual(len(self.ledger([a,b])),2,changes)
        for old,new in [('789','790'),('天猫积枳分','京东积分'),('预计','最高'),('可得','已到账')]:
            a,b=self.pair('COINS')
            for key in ('text','source_text','condition'):b[key]=b[key].replace(old,new)
            self.assertEqual(len(self.ledger([a,b])),2,(old,new))
        for field in ('source_fragments','source_variants'):
            a,b=self.pair('COINS')
            for row,term in ((a,'仅88VIP会员可得'),(b,'仅普通会员可得')):
                if field=='source_fragments':row[field].append(term)
                else:row[field]=[{'condition':term,'source_text':term}]
            self.assertEqual(len(self.ledger([a,b])),2,field)

    def test_reward_metadata_conflicts_keep_distinct_ids_for_frontend(self):
        template=self.ledger([self.pair('COINS')[0]])[0]
        for key,value in [('expiry_text','有效期至2027.01.01'),('redemption_text','积分不可抵现'),
                          ('direction','redemption'),('quantity',790),('unit','京豆'),('program','另一积分计划')]:
            a,b=copy.deepcopy(template),copy.deepcopy(template)
            b['reward'][key]=value
            rows=deduplicate_offers([a,b])
            self.assertEqual(len(rows),2,(key,value))
            self.assertNotEqual(rows[0]['fact_id'],rows[1]['fact_id'],key)

    def test_rule_alias_is_only_the_complete_numeric_free_fixed_notice(self):
        base=self.fixture()['offer_rules'][0]
        for change in ({'scope_label':'另一分区'}, {'applies_to_text':'活动优惠'},
                       {'source_text':base['source_text'].replace('预估值','预估值100元')},
                       {'source_text':base['source_text']+'；有效期至2027.01.01'}):
            report=purchase_report({'offer_rules':[base,{**base,**change}]})
            self.assertEqual(len(report['offer_rules']),2,change)
        other={**base,'kind':'non_stackable','source_text':base['source_text']+'；以下优惠不可叠加使用'}
        report=purchase_report({'offer_rules':[base,other]})
        self.assertEqual(len(report['offer_rules']),2)
        self.assertEqual({row['kind'] for row in report['offer_rules']},{'price_estimate','non_stackable'})


if __name__=='__main__':unittest.main()
