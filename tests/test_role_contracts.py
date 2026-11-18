import json
from pathlib import Path
import re
import unittest

from dealpilot_algorithm.roles import (
    COMMON, SCHEMAS, ROLE_GUIDANCE, business_guidance, guidance_for, schema_for,
)


class OutputContractTests(unittest.TestCase):
    def test_every_contract_is_closed_and_complete(self):
        contracts = [schema_for(role) for role in SCHEMAS]
        contracts += [schema_for('page_info', task) for task in
                      ('CANDIDATES_SCORED', 'DETAIL_OFFER_ENTRY', 'READ_OFFERS', 'CART_FACTS')]
        contracts += [schema_for('demand', task) for task in
                      ('propose_purchase_goals', 'resolve_current_product', 'interpret_supplement')]
        def check(node):
            if node.get('type') == 'object':
                self.assertIs(node['additionalProperties'], False)
                self.assertEqual(set(node['required']), set(node['properties']))
                for child in node['properties'].values():
                    check(child)
            if 'items' in node:
                check(node['items'])
        for contract in contracts:
            check(contract)

    def test_field_meanings_and_limits_do_not_leak_between_shared_definitions(self):
        contract = schema_for('page_info', 'CANDIDATES_SCORED')
        props = contract['properties']
        candidate = props['data']['properties']['candidates']['items']['properties']
        self.assertEqual(props['summary']['maxLength'], 80)
        self.assertNotIn('maxLength', candidate['title'])
        self.assertNotIn('maximum', candidate['x'])
        self.assertEqual(candidate['score']['maximum'], 100)
        props['summary']['maxLength'] = 1
        self.assertEqual(schema_for('page_info', 'CANDIDATES_SCORED')['properties']['summary']['maxLength'], 80)

    def test_parallel_detail_readers_have_separate_contracts_and_business_scopes(self):
        expected = {'identity': {'page', 'details', 'identity_bounds'},
                    'discount': {'page', 'discount', 'footer_bounds'}}
        for section, fields in expected.items():
            schema = schema_for('page_info', 'DETAIL_OFFER_ENTRY', section)
            self.assertEqual(set(schema['properties']['data']['properties']), fields)
            self.assertEqual(set(schema['properties']['data']['required']), fields)
        self.assertIn('不读取优惠', guidance_for('page_info', 'DETAIL_OFFER_ENTRY', 'identity'))
        self.assertIn('不核对商品身份', guidance_for('page_info', 'DETAIL_OFFER_ENTRY', 'discount'))
        with self.assertRaises(ValueError):
            schema_for('page_info', 'DETAIL_OFFER_ENTRY', 'invalid')

    def test_prompts_do_not_contain_output_field_rules(self):
        prompts = [COMMON, *ROLE_GUIDANCE.values()]
        prompts += [guidance_for(role, task, section) for role, task, section in (
            ('demand', 'interpret_supplement', None), ('demand', 'propose_purchase_goals', None),
            ('demand', 'prepare_platform_search', None),
            ('page_info', 'READ_OFFERS', None), ('page_info', 'CART_FACTS', None),
            ('page_info', 'DETAIL_OFFER_ENTRY', None), ('page_info', 'DETAIL_OFFER_ENTRY', 'identity'),
            ('page_info', 'DETAIL_OFFER_ENTRY', 'discount'),
            ('evidence_reviewer', 'verify_opened_detail_identity', None),
            ('evidence_reviewer', 'verify_cart_quote', None))]
        prompts += [path.read_text() for path in (Path(__file__).resolve().parents[1] / 'dealpilot_algorithm/prompts').glob('*.txt')]
        for prompt in prompts:
            self.assertNotRegex(prompt, r'json_schema|output_schema|additionalProperties|必填|枚举')
            self.assertNotRegex(prompt, r'(?<![\w])(?:footer_bounds|identity_bounds|evidence_refs|missing_fields|target_identity_supported|amount_minor|product_options|status|summary|data)(?![\w])')

    def test_old_experience_retains_business_advice_and_removes_contract_injection(self):
        text = ('先观察弹窗是否遮挡搜索。顶层只允许 status、data。'
                'footer_bounds 必须放到 data。领取之后核对页面变化。'
                '严格输出 JSON Schema。')
        cleaned = business_guidance(text)
        self.assertEqual(cleaned, '先观察弹窗是否遮挡搜索。领取之后核对页面变化。')


if __name__ == '__main__':
    unittest.main()
