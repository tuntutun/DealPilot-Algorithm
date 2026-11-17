import unittest
from unittest.mock import Mock

from dealpilot_algorithm.workflow import AlgorithmWorkflow


class SearchSetupTests(unittest.TestCase):
    def test_temporal_request_waits_for_search_setup_without_calling_a_model(self):
        flow = AlgorithmWorkflow()
        flow.store = Mock()
        flow.store.get_task.return_value = {'input': {'text': '最新款笔记本'}}
        flow.engine = Mock(supports_goal_options=True, supports_web_research=True)
        flow.engine.research_configuration_required.return_value = True
        flow._call, flow._human = Mock(), Mock()
        flow._demand('t', {}, 0)
        flow._call.assert_not_called()
        self.assertEqual(flow._human.call_args.args[3], 'configure_search')

    def test_known_product_link_does_not_require_web_search_setup(self):
        flow = AlgorithmWorkflow()
        flow.store = Mock()
        flow.store.get_task.return_value = {'input': {'url': 'https://item.jd.com/123.html', 'text': '', 'quantity': 1}}
        flow.engine = Mock(supports_goal_options=True, supports_web_research=True)
        flow.engine.research_configuration_required.return_value = True
        flow._call, flow._human, flow._save = Mock(), Mock(), Mock()
        context = {'runtime': {'stage': 'demand'}}
        flow._demand('t', context, 0)
        flow._call.assert_not_called()
        flow._human.assert_not_called()
        self.assertEqual(context['source_link'], 'https://item.jd.com/123.html')


if __name__ == '__main__':
    unittest.main()
