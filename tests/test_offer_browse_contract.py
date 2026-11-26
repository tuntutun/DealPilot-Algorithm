import unittest
from dealpilot_algorithm.guided_contract import model_contract, schema_for_guided


class OfferBrowseContractTests(unittest.TestCase):
    def test_every_nested_object_is_closed_and_no_money_or_unbounded_action_exists(self):
        schema=schema_for_guided('page_info','READONLY_OFFER_BROWSE')
        def visit(node):
            if node.get('type')=='object':
                self.assertFalse(node['additionalProperties'])
                self.assertEqual(set(node['required']),set(node['properties']))
                self.assertNotIn('amount_minor',node['properties'])
                self.assertNotIn('x',node['properties'])
                for child in node['properties'].values():visit(child)
            if 'items' in node:visit(node['items'])
            for child in node.get('anyOf',[]):visit(child)
        visit(schema)
        data=schema['properties']['data']['properties']
        self.assertIn({'type':'null'},data['proposal']['anyOf'])
        action=data['proposal']['anyOf'][0]['properties']
        self.assertEqual(set(action['purpose']['enum']),{'OPEN_OFFERS','EXPAND_DETAILS','SWITCH_SECTION','CLOSE_VIEW'})
        self.assertEqual(action['bounds']['items']['maximum'],1000)

    def test_business_rules_reach_guided_runtime_contract_and_do_not_enable_purchasing(self):
        contract=model_contract('page_info','READONLY_OFFER_BROWSE')
        policy=contract['readonly_offer_browse']
        self.assertIn('加购',policy['forbidden']);self.assertIn('认证',policy['forbidden'])
        self.assertIn('前后两张图',policy['transition']);self.assertIn('最多两次',policy['limits'])
        self.assertFalse(contract['permissions']['pay'])
        self.assertEqual(contract['positions']['unit'],'normalized_1000')


if __name__=='__main__':unittest.main()
