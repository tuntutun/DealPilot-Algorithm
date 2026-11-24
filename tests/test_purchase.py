import unittest
from dealpilot_algorithm.purchase import purchase_report


class PurchaseEvidenceTests(unittest.TestCase):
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
