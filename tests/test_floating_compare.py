import unittest

from dealpilot_algorithm.floating_compare import model_contract, validate


def row(match, i):
    return dict(id=i, match=match, evidence='原图和候选配色一致', reason='按商品图和尺码表核对')


class CompareTest(unittest.TestCase):
    def test_mapped_rank_puts_pending_candidates_before_known_differences(self):
        rows = [dict(row('near', 1), needsEvidence=False), dict(row('same', 2), needsEvidence=True),
                dict(row('same', 3), needsEvidence=False)]
        output = validate('rank', dict(items=rows), dict(cards=[dict(id=i) for i in (1, 2, 3)]), mapped=True)
        self.assertEqual([(3, 'same'), (2, 'near'), (1, 'near')],
                         [(r['id'], r['match']) for r in output['items']])
        self.assertNotIn('dimensions', model_contract('panel')[1]['properties'])
        self.assertIn('dimensions', model_contract('panel', True)[1]['properties'])

    def mapping(self, stage='panel', src='500 mL', dst='0.5L', verdict='equal',
                pending=True, known=True, **more):
        data = dict(source=dict(specs=[src], qty=2, modelKnown=known), selected=[dst],
                    candidate=dict(match='near', needsEvidence=pending), controls=[dict(id=1)], qty=2,
                    plan=dict(specs=[dst], match='same', equivalent=True))
        pair = dict(source=src, target=dst, verdict=verdict, evidence='面板已选摘要')
        result = dict(match='same', reason='同款', evidence='图和款号吻合', identity='same',
                      dimensions=[pair], specs=[dst])
        if stage == 'preadd':
            result.update(confirmed=True, qty=2)
        else:
            result.update(equivalent=True, item='X201', shop='')
            result.update(dict(qty=2, origin='selected') if stage == 'cart_match' else dict(optionIds=[1]))
        return validate(stage, dict(result, **more), data, mapped=True)

    def test_real_panel_evidence_can_resolve_pending_but_not_a_known_difference(self):
        self.assertEqual('same', self.mapping()['match'])
        self.assertTrue(self.mapping(src='黑色', dst='曜石黑')['equivalent'])
        for args in [dict(pending=False), dict(identity='different'), dict(verdict='different')]:
            panel = self.mapping(**args)
            self.assertEqual('near', panel['match'])
            self.assertFalse(panel['equivalent'])
        self.assertFalse(self.mapping(stage='cart_match', known=False)['equivalent'])

    def test_missing_or_unbound_evidence_cannot_authorize_a_write(self):
        for args in [dict(known=False), dict(dimensions=[]), dict(identity='unknown'), dict(verdict='unknown'),
                     dict(specs=['1L']), dict(dimensions=[dict(source='500 mL', target='0.5L',
                                                           verdict='equal', evidence='')])]:
            self.assertTrue(self.mapping(**args)['needsEvidence'])
            self.assertFalse(self.mapping(stage='preadd', **args)['confirmed'])
            self.assertFalse(self.mapping(stage='cart_match', **args)['equivalent'])

    def test_explicit_conflicts_override_even_an_optimistic_model(self):
        for args in [dict(verdict='conflict'), dict(identity='conflict'), dict(src='EU 42', dst='41码'),
                     dict(src='512GB', dst='256GB'), dict(src='12GB+512GB', dst='12GB+256GB')]:
            self.assertEqual('skip', self.mapping(**args)['match'])
            self.assertFalse(self.mapping(stage='preadd', **args)['confirmed'])
            self.assertEqual('skip', self.mapping(stage='cart_match', **args)['match'])

    def test_cart_sku_needs_observed_selection_and_row_quantity(self):
        cart = dict(mode='cartSku', qty=2, selected=['星河蓝', '12GB+256GB'])
        product = dict(name='手机', item='X18', shop='品牌店', specs=['星河蓝', '12GB+256GB'], qty=2,
                       unit='台', modelKnown=True, origin='selected', query=' X18 256GB ', reason='面板选中')
        self.assertEqual('X18 256GB', validate('selection', product.copy(), cart)['query'])
        for change in (dict(qty=1), dict(specs=[]), dict(specs=[' ']), dict(item=''),
                       dict(origin='default'), dict(origin='inferred')):
            with self.assertRaises(ValueError):
                validate('selection', dict(product, **change), cart)
        with self.assertRaises(ValueError):
            validate('selection', product, dict(cart, qty=0))

    def test_observed_partial_name_needs_another_look_then_searches_only_known_facts(self):
        cart = dict(mode='cartSku', qty=1, title='【补贴】小米1', observeCart=True)
        item = dict(name='【补贴】小米1', item='小米1', shop='数码专营店', specs=['白色', '12GB+512GB'],
                    qty=1, origin='selected', query='小米1', reason='高亮', modelKnown=False, unit='台')
        for known in (False, True):
            with self.assertRaisesRegex(ValueError, 'short_identity'):
                validate('selection', dict(item, modelKnown=known), cart)
        again = dict(cart, secondLook=True)
        result = validate('selection', item.copy(), again)
        self.assertEqual('小米 白色 12GB+512GB', result['query'])
        self.assertFalse(result['modelKnown'])
        self.assertEqual(result['query'], validate('selection', dict(item, item='小米'), again)['query'])
        with self.assertRaisesRegex(ValueError, 'insufficient_identity'):
            validate('selection', item.copy(), dict(again, title='别的品牌'))
        full = dict(item, name='小米18 Pro', item='小米18 Pro', query='小米18 Pro 512GB', modelKnown=True)
        self.assertEqual(full, validate('selection', full.copy(), again))
        self.assertEqual(item, validate('selection', item.copy(), dict(cart, observeCart=False)))

    def test_other_cart_also_requires_actual_selection(self):
        data = dict(qty=2, source=dict(qty=2, specs=['黑色', '500mL']))
        item = dict(shop='旗舰店', item='水杯', specs=['曜黑', '0.5L'], qty=2, origin='selected',
                    match='same', evidence='两边选中框一致', reason='颜色与容量对应', equivalent=True)
        self.assertTrue(validate('cart_match', item.copy(), data)['equivalent'])
        other = validate('cart_match', dict(item, qty=1), dict(data, qty=1))
        self.assertEqual('near', other['match'])
        self.assertFalse(other['equivalent'])
        for bad in (dict(origin='unknown'), dict(qty=1), dict(specs=[]), dict(evidence='')):
            with self.assertRaises(ValueError):
                validate('cart_match', dict(item, **bad), data)

    def test_audit_is_independent_of_suggested_controls_and_never_upgrades_near(self):
        data = dict(plan=dict(match='same', equivalent=True, specs=['曜黑', '0.5L']),
                    source=dict(qty=2), qty=2, selected=['曜黑', '0.5L'])
        audit = dict(match='same', specs=['曜黑', '0.5L'], qty=2, confirmed=True,
                     evidence='两项选中框，数量2', reason='黑色与曜黑包装相同')
        self.assertTrue(validate('preadd', audit.copy(), data)['confirmed'])
        for change in (dict(qty=1), dict(specs=[]), dict(specs=[' ']), dict(match='skip')):
            self.assertFalse(validate('preadd', dict(audit, **change), data)['confirmed'])
        for change in (dict(selected=[]), dict(qty=1), dict(source=dict(qty=3))):
            self.assertFalse(validate('preadd', audit.copy(), dict(data, **change))['confirmed'])
        data['plan']['match'] = 'near'
        self.assertEqual('near', validate('preadd', audit.copy(), data)['match'])
        for bad in (dict(evidence=''), dict(confirmed=1), dict(action='click')):
            with self.assertRaises(ValueError):
                validate('preadd', dict(audit, **bad), data)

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
