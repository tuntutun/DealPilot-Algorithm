import unittest
from unittest.mock import Mock

from dealpilot_algorithm.guided_contract import execution_contract, model_contract, schema_for_guided
from dealpilot_algorithm.roles import guidance_for, schema_for
from dealpilot_algorithm.workflow import AlgorithmWorkflow, _needs_current_product


class DemandPolicyTests(unittest.TestCase):
    def test_explicit_current_release_and_availability_terms_require_fresh_sources(self):
        for text in ['今年的轻薄本','本年度跑鞋','2026款洗衣机','2026 年款运动鞋',
                     '当前在售的平板','这款还在售吗','最近发布的手机','这一代旗舰']:
            self.assertTrue(_needs_current_product(text),text)
        for text in ['某品牌轻便运动鞋','型号2026的零件','小米18 Pro','预算2026元的手机']:
            self.assertFalse(_needs_current_product(text),text)

    def test_guided_requests_receive_intent_and_search_grounding_rules(self):
        policy = model_contract('demand', 'prepare_platform_search')['demand']
        self.assertEqual(policy['intent']['authority'], ['current_user_input','explicit_user_corrections'])
        self.assertEqual(policy['intent']['unknown_platform'], 'UNKNOWN')
        self.assertFalse(policy['intent']['invent_budget_specification_or_platform'])
        self.assertFalse(policy['intent']['reference_image_proves_selection'])
        self.assertEqual(policy['research']['source_authority'], 'sources_returned_by_this_request')
        self.assertFalse(policy['research']['search_success_proves_latest'])
        self.assertIn('claim_supported_by_source', policy['research']['verify'])
        self.assertEqual(policy['presentation']['required_unknown_count'], 0)
        self.assertEqual(policy['handoff']['product_specification_quantity_and_add_owner'], 'user')
        self.assertNotIn('demand', model_contract('page_info','READ_OFFERS'))

    def test_confirmation_schema_is_bounded_without_forcing_unknowns_or_new_fields(self):
        schema = schema_for_guided('demand','prepare_platform_search')
        data = schema['properties']['data']['properties']
        self.assertEqual(set(data), {'product_goal','source_platform','search_query','requirements','unknowns'})
        self.assertEqual(data['source_platform']['enum'], ['TAOBAO_FAMILY','JD','UNKNOWN'])
        self.assertIn('未明确型号', data['product_goal']['description'])
        self.assertIn('本次实际输入', schema['properties']['evidence_refs']['description'])
        self.assertEqual(data['product_goal']['maxLength'],100)
        self.assertEqual(data['search_query']['maxLength'],120)
        self.assertEqual(data['requirements']['maxItems'],6)
        self.assertEqual(data['unknowns']['maxItems'],3)
        self.assertNotIn('minItems',data['unknowns'])
        self.assertTrue(data['requirements']['uniqueItems'])

    def test_role_and_guided_contracts_share_rules_without_mutating_other_roles(self):
        contract=model_contract('demand','prepare_platform_search')
        self.assertEqual(contract['demand']['guidance'],guidance_for('demand','prepare_platform_search'))
        contract['demand']['intent']['unknown_platform']='JD'
        self.assertEqual(model_contract('demand','prepare_platform_search')['demand']['intent']['unknown_platform'],'UNKNOWN')
        schema=schema_for('demand','prepare_platform_search')
        schema['properties']['data']['properties']['unknowns']['maxItems']=1
        self.assertEqual(schema_for('demand','prepare_platform_search')['properties']['data']['properties']['unknowns']['maxItems'],3)
        self.assertNotIn('maxItems',schema_for('promotion')['properties']['data']['properties']['unknowns'])

    def test_new_tasks_keep_add_owned_by_user_and_old_locator_is_explicitly_scoped(self):
        normal=execution_contract()
        self.assertFalse(normal['permissions']['add_selected_after_handoff'])
        self.assertEqual(normal['selection']['handoff'],'verify_cart')
        self.assertNotIn('add_selected_sku',normal['selection']['sequence'])
        legacy=model_contract('page_info','LOCATE_SELECTED_ADD_ACTION')
        self.assertTrue(legacy['visual_selection_action']['legacy_authorized_handoff_only'])
        self.assertTrue(legacy['permissions']['add_selected_after_handoff'])
        self.assertFalse(model_contract('demand','prepare_platform_search')['permissions']['add_selected_after_handoff'])
        self.assertFalse(legacy['permissions']['pay'])

    def test_named_product_interpretation_does_not_request_online_research(self):
        flow=AlgorithmWorkflow()
        flow.store=Mock()
        flow.store.get_task.return_value={'input':{'text':'某品牌轻便运动鞋','images':[]}}
        flow.engine=Mock(supports_goal_options=True,supports_web_research=True)
        flow._call=Mock(return_value={'data':{'product_goal':'某品牌轻便运动鞋','source_platform':'UNKNOWN',
            'product_options':[{'name':'某品牌轻便运动鞋','search_query':'某品牌 轻便 运动鞋',
                'attributes':[],'unknowns':[],'evidence_refs':[]}]}})
        flow._human=Mock()
        context={}
        flow._demand('task',context,0)
        self.assertFalse(flow._call.call_args.args[3]['web_search'])
        flow.engine.research_configuration_required.assert_not_called()
        flow.engine.research_sources.assert_not_called()
        option=context['current_product_options']['options'][0]
        self.assertEqual(option['demand']['source_platform'],'UNKNOWN')
        self.assertEqual(option['demand']['unknowns'],[])
        self.assertEqual(flow._human.call_args.args[3],'choose_product_goal')


if __name__=='__main__':unittest.main()
