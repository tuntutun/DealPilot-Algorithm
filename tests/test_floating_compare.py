import unittest

from dealpilot_algorithm.floating_compare import validate


def row(match, i):
    return dict(id=i, match=match, evidence='原图和候选配色一致', reason='按商品图和尺码表核对')


class CompareTest(unittest.TestCase):
    def test_rank_preserves_similar_and_sorts_by_evidence_not_store(self):
        result = validate('rank', {'items': [row('near', 2), row('same', 1), row('skip', 3)]},
                          {'cards': [{'id': i} for i in range(1, 4)]})
        self.assertEqual([1, 2, 3], [item['id'] for item in result['items']])

    def test_bad_candidate_or_untrusted_fields(self):
        for entries in ([row('same', 2)], [row('same', 1)] * 2,
                        [dict(row('same', 1), evidence='')], [dict(row('same', 1), price=300)]):
            with self.assertRaises(ValueError):
                validate('rank', {'items': entries}, {'cards': [{'id': 1}]})

    def test_no_invented_or_duplicate_controls(self):
        for controls in ([7, 7], [8]):
            with self.assertRaises(ValueError):
                self.panel('same', True, controls)

    def panel(self, match, equivalent, controls, specs=None):
        decision = row(match, 1)
        decision.pop('id')
        return validate('panel', dict(decision, item='鞋A12', shop='', specs=specs or ['曜石黑', 'EU42'],
                                      equivalent=equivalent, optionIds=controls),
                        dict(source={'specs': ['黑色', '42']}, candidate={'match': 'same'}, controls=[{'id': 7}]))

    def test_different_spelling_accepts_documented_mapping_only(self):
        self.assertEqual(self.panel('same', True, [7])['match'], 'same')
        self.assertEqual(self.panel('same', False, [7])['match'], 'near')
        self.assertEqual(self.panel('skip', False, [], ['41'])['match'], 'skip')

    def test_missing_model_allowed_but_quantity_cannot_change(self):
        result = dict(name='跑鞋', item='跑鞋', shop='', specs=['黑色'], qty=2, unit='双', modelKnown=False,
                      reason='未标型号，按图片找', query='黑色跑鞋', origin='inferred')
        self.assertFalse(validate('selection', result, {'qty': 2})['modelKnown'])
        with self.assertRaises(ValueError):
            validate('selection', result, {'qty': 1})
