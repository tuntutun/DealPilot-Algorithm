import unittest
from dealpilot_algorithm.purchase import purchase_report


class PurchaseEvidenceTests(unittest.TestCase):
    def test_pixel_bound_observed_points_are_retained_without_accepting_ocr_cash(self):
        text='天猫积分购买预计可得1299积分'
        row={'text':text,'source_text':text,'condition':text,'kind':'POINTS','verification':'image_observed',
             'evidence_origin':'saved_image_ocr','evidence_binding':'ocr_reward_region','evidence_ref':'saved',
             'evidence_refs':['saved'],'evidence_bounds':[47,2129,687,2170],
             'observed_reward':{'quantity':1299,'unit':'积分'},'amount_minor':129900}
        report=purchase_report({'offers':[row],'cart_frame_ref':'cart','cart':{'target_total_minor':1445100}},quote_verified=True)
        self.assertEqual(report['benefits'][0]['reward']['quantity'],1299)
        self.assertEqual(report['benefits'][0]['reward']['quantity_basis'],'estimated')
        self.assertEqual(report['benefits'][0]['reward']['status'],'conditional')
        self.assertEqual(report['baseline']['amount_minor'],1445100)
        self.assertIsNone(report['benefits'][0]['amount_minor'])
        self.assertFalse(report['opportunities'])
        for change in [{'evidence_origin':'model'},{'evidence_bounds':None},{'evidence_ref':None},
                       {'evidence_refs':['other']},{'kind':'DIRECT_DISCOUNT'},
                       {'observed_reward':{'quantity':1300,'unit':'积分'}},
                       {'text':'立减1299元','source_text':'立减1299元','condition':'立减1299元'}]:
            self.assertFalse(purchase_report({'offers':[{**row,**change}]})['benefits'],change)

    def test_jd_maximum_coins_keep_quantity_conditions_and_unknown_redemption(self):
        text='京东购物返京豆，订单完成后最高可返539京豆。特殊渠道订单不参与购物返豆，以订单实际返豆为准。'
        report=purchase_report({'offers':[{'text':text,'kind':'COINS','verification':'image_verified',
            'evidence_ref':'jd-offer','condition':'订单完成后，以订单实际返豆为准，特殊渠道订单不参与'}]})
        fact=report['benefits'][0]; reward=fact['reward']
        self.assertEqual((reward['quantity'],reward['unit'],reward['quantity_basis']),(539,'京豆','up_to'))
        self.assertEqual(reward['status'],'conditional')
        self.assertIsNone(reward['cash_equivalent_minor'])
        self.assertIsNone(reward['expiry_text'])
        self.assertIsNone(reward['redemption_text'])
        self.assertEqual(reward['evidence_refs'],['jd-offer'])
        self.assertIn('订单完成',reward['condition'])

    def test_points_credit_and_redemption_rules_require_explicit_observation(self):
        from dealpilot_algorithm.purchase import offer_ledger
        row=offer_ledger([{'text':'已到账600积分。有效期至2027-01-01。100积分可抵扣1元',
                          'kind':'POINTS','verification':'image_verified','evidence_ref':'account'}])[0]
        reward=row['reward']
        self.assertEqual((reward['quantity'],reward['status']),(600,'credited'))
        self.assertEqual(reward['expiry_text'],'有效期至2027-01-01')
        self.assertEqual(reward['redemption_text'],'100积分可抵扣1元')
        self.assertIsNone(reward['cash_equivalent_minor'])

    def test_non_cash_offer_terms_never_become_cash_discount_opportunities(self):
        offers=[('国家贴息 白条24期息费5折 最高省息费1423.92元','PAYMENT','financing_benefit'),
                ('下单返9折券 收货后返券','PERCENT_DISCOUNT','later_reward'),
                ('最高返539京豆','COINS','points'),
                ('免费开通 再享海底捞69折','PERCENT_DISCOUNT','membership_benefit'),
                ('5折','PERCENT_DISCOUNT','unconfirmed_benefit')]
        for text,kind,expected in offers:
            with self.subTest(text=text):
                report=purchase_report({'cart_frame_ref':'cart','cart':{'target_total_minor':1078800},
                    'offers':[{'text':text,'kind':kind,'verification':'image_verified','evidence_ref':'offer',
                               'amount_minor':142392,'percent_off':50}]},quote_verified=True)
                fact=report['offer_ledger'][0]
                self.assertEqual(fact['benefit_type'],expected)
                self.assertEqual(fact['source_text'],text)
                self.assertIsNone(fact['amount_minor'])
                self.assertIsNone(fact['percent_off'])
                self.assertFalse(report['opportunities'])
                self.assertEqual(report['baseline']['amount_minor'],1078800)

    def test_real_current_payment_discount_remains_a_conditional_opportunity(self):
        report=purchase_report({'offers':[{'text':'指定银行卡支付立减140元','kind':'PAYMENT',
            'condition':'指定银行卡','amount_minor':14000,'verification':'image_verified','evidence_ref':'offer'}]})
        self.assertEqual(report['offer_ledger'][0]['benefit_type'],'cash_discount')
        self.assertEqual(report['opportunities'][0]['status'],'conditions_pending')
        self.assertIsNone(report['opportunities'][0]['savings_minor'])

    def test_claimed_coupon_never_reduces_observed_total_or_becomes_applied(self):
        report=purchase_report({'platform':'JD','cart_frame_ref':'cart','cart':{'target_total_minor':30000},
            'offers':[{'text':'满300减20 已领取','kind':'SHOP_COUPON','state':'CLAIMED','amount_minor':2000,
                       'verification':'image_verified','evidence_ref':'offer','application':'observed'}]},quote_verified=True)
        self.assertEqual(report['baseline']['amount_minor'],30000)
        self.assertEqual(report['offer_ledger'][0]['claim_status'],'claimed')
        self.assertEqual(report['offer_ledger'][0]['application_basis'],'unconfirmed')
        self.assertIsNone(report['opportunities'][0]['amount_minor'])
        self.assertIsNone(report['opportunities'][0]['savings_minor'])

    def test_points_and_gifts_never_reduce_cash_and_partial_offers_do_not_block_quote(self):
        report=purchase_report({'cart_frame_ref':'cart','cart':{'target_total_minor':599900},
            'offers':[{'text':'预计可得599积分','amount_minor':59900,'verification':'image_verified','evidence_ref':'offer'}],
            'offer_missing_information':[{'field':'membership','reason':'unknown'}]},quote_verified=True)
        self.assertEqual(report['baseline']['status'],'verified')
        self.assertEqual(report['baseline']['amount_minor'],599900)
        self.assertIsNone(report['benefits'][0]['amount_minor'])
        self.assertFalse(report['missing_information'][0]['blocks_cart_quote'])
        self.assertFalse(report['opportunities'])

    def test_user_basket_total_is_not_a_target_item_price(self):
        result=purchase_report({'cart_frame_ref':'fresh','cart_observing':True,'cart':{
            'quote_scope':'user_selected_cart','basket_total_minor':88000,'target_total_minor':None,
            'selected_count':2,'selected_items':[{'title':'A','quantity':1},{'title':'B','quantity':1}],
            'item_details_complete':True}},quote_verified=True)
        base=result['baseline']
        self.assertEqual(base['amount_minor'],88000)
        self.assertEqual(base['price_basis'],'user_selected_cart_total')
        self.assertIsNone(base['product'])
        self.assertEqual(len(base['items']),2)

    def test_old_or_unverified_amount_is_never_a_verified_quote(self):
        result=purchase_report({'cart_frame_ref':'old','cart':{'target_total_minor':10000}})
        self.assertIsNone(result['baseline']['amount_minor'])
        result=purchase_report({'cart':{'target_total_minor':10000}},quote_verified=True)
        self.assertEqual(result['baseline']['status'],'pending')

    def test_equal_amounts_from_different_offers_keep_distinct_evidence(self):
        offers=[{'text':text,'amount_minor':500,'verification':'image_verified','evidence_ref':str(i)}
                for i,text in enumerate(['店铺会员券满5.01减5','平台券满5.01减5'])]
        ledger=purchase_report({'offers':offers})['offer_ledger']
        self.assertNotEqual(ledger[0]['fact_id'],ledger[1]['fact_id'])

    def test_cart_threshold_reductions_are_structured_beside_the_observed_total(self):
        cart={'quote_scope':'user_selected_cart','basket_total_minor':47000,'selected_count':2,
              'threshold_promotions':{'promotions':[
                  {'text':'店铺满减 每满300减30 已减30','kind':'STORE_THRESHOLD','status':'applied',
                   'rule':{'every':True,'threshold_minor':30000,'threshold_items':None,'reduction_minor':3000},
                   'applied_minor':3000,'gap':None,'region':'list','verification':'image_and_tree',
                   'evidence_ref':'cart','evidence_bounds':[0,1,2,3]},
                  {'text':'跨店满减 满500减50 还差30元可减50','kind':'CROSS_STORE_THRESHOLD','status':'gap',
                   'rule':{'every':False,'threshold_minor':50000,'threshold_items':None,'reduction_minor':5000},
                   'applied_minor':None,'gap':{'gap_minor':3000,'gap_items':None,'saving_minor':5000},
                   'region':'list','verification':'image_only','evidence_ref':'cart','evidence_bounds':[0,4,2,6]}],
                  'discount_summary':[{'text':'共减¥30','amount_minor':3000,'verification':'image_only','evidence_ref':'cart'}],
                  'discount_total_minor':3000}}
        report=purchase_report({'cart_frame_ref':'cart','cart':cart},quote_verified=True)
        promo=report['cart_promotions']
        self.assertEqual(report['baseline']['amount_minor'],47000)
        self.assertEqual(promo['status'],'recorded')
        self.assertFalse(promo['subtracted_from_baseline'])
        met,unmet=promo['items']
        self.assertEqual((met['status'],met['threshold_minor'],met['reduction_minor'],met['applied_minor'],met['every']),
                         ('threshold_met',30000,3000,3000,True))
        self.assertEqual(met['counted_in_baseline'],'platform_total')
        self.assertEqual((unmet['status'],unmet['gap_minor'],unmet['gap_saving_minor']),('threshold_not_met',3000,5000))
        self.assertFalse(unmet['counted_in_baseline'])
        self.assertEqual(promo['discount_total_minor'],3000)

    def test_cart_without_a_promotion_reading_is_not_reported_as_none(self):
        self.assertEqual(purchase_report({'cart':{}})['cart_promotions']['status'],'not_read')
        empty=purchase_report({'cart':{'threshold_promotions':{'promotions':[],'discount_summary':[],'discount_total_minor':None}}})
        self.assertEqual(empty['cart_promotions']['status'],'none_visible')
