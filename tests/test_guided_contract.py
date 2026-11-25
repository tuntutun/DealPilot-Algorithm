import unittest
from dealpilot_algorithm.guided_contract import execution_contract, model_contract, schema_for_guided


class GuidedContractTests(unittest.TestCase):
    def test_visual_add_locator_has_a_closed_current_image_action_contract(self):
        schema = schema_for_guided('page_info', 'LOCATE_SELECTED_ADD_ACTION')
        data = schema['properties']['data']
        action = data['properties']['action']['anyOf'][0]
        self.assertFalse(data['additionalProperties'])
        self.assertEqual(set(data['properties']), set(data['required']))
        self.assertEqual(action['properties']['purpose']['enum'], ['ADD_TO_CART','CONFIRM_SELECTED_SKU'])
        self.assertEqual(action['properties']['bounds']['items']['maximum'], 1000)
        self.assertEqual(action['properties']['coordinate_space']['enum'], ['normalized_1000'])
        self.assertIn({'type':'null'}, data['properties']['action']['anyOf'])
        policy = model_contract('page_info', 'LOCATE_SELECTED_ADD_ACTION')['visual_selection_action']
        self.assertTrue(policy['unknown_spec_does_not_hide_visible_add_button'])
        self.assertIn('pay', policy['forbidden_purposes'])
        self.assertIn('change_specification', policy['forbidden_purposes'])
        contract = model_contract('page_info', 'LOCATE_SELECTED_ADD_ACTION')
        self.assertEqual(contract['positions']['unit'], 'normalized_1000')
        self.assertEqual(contract['positions']['coordinate_space'], action['properties']['coordinate_space']['enum'][0])
        self.assertIn('单独一行', contract['positions']['collection'])
        self.assertNotEqual(execution_contract()['positions']['unit'], 'normalized_1000')

    def test_contract_cannot_be_modified_by_one_request(self):
        first = model_contract('page_info', 'READ_OFFERS')
        first['permissions']['pay'] = True
        self.assertFalse(execution_contract()['permissions']['pay'])
        self.assertEqual(execution_contract()['selection']['semantic_verification_stage'], 'cart')
        self.assertFalse(execution_contract()['retry']['replay_uncertain_add'])

    def test_offer_and_selection_rules_belong_to_closed_json_contracts(self):
        schema = schema_for_guided('page_info', 'READ_OFFERS')
        def check(node):
            if node.get('type') == 'object':
                self.assertFalse(node['additionalProperties'])
                self.assertEqual(set(node['properties']), set(node['required']))
                for child in node['properties'].values(): check(child)
            if 'items' in node: check(node['items'])
        check(schema)
        cart_schema=schema_for_guided('page_info','CART_FACTS')
        check(cart_schema)
        cart=cart_schema['properties']['data']['properties']['cart']
        self.assertTrue({'row_bounds','checkbox_bounds','quantity_bounds'}.issubset(cart['required']))
        discount = schema['properties']['data']['properties']['discount']['properties']
        self.assertIn('source_fragments', discount['offers']['items']['required'])
        self.assertIn('display_price', discount)
        self.assertEqual(model_contract('evidence_reviewer', 'verify_user_selection_in_cart')['comparison']['reference_image_index'], 0)
