"""The guided phone flow's JSON contract; policy is data, enforced by the host."""
import copy
import json
from pathlib import Path

_CONTRACT = json.loads(Path(__file__).with_suffix('.json').read_text())


def execution_contract():
    return copy.deepcopy(_CONTRACT)


def model_contract(role, subtask=None, section=None):
    contract = execution_contract()
    contract['task'] = {'role': role, 'subtask': subtask, 'section': section}
    if subtask == 'verify_user_selection_in_cart':
        contract['comparison'] = {
            'reference_image_index': 0, 'observed_image_index': 1,
            'compare': ['product_identity', 'selected_configuration', 'quantity'],
            'ignore': ['initial_listing_configuration', 'cart_checkbox', 'price'],
            'missing_is_mismatch': False,
        }
    return contract


def schema_for_guided(role, subtask=None, section=None):
    from .roles import schema_for, obj, arr, I, S, NI, NS
    schema = schema_for(role, subtask, section)
    def bounds():
        return {'type': 'array', 'items': {'type': 'integer', 'minimum': 0},
                'anyOf': [{'maxItems': 0}, {'minItems': 4, 'maxItems': 4}],
                'description': '本条事实所在区域的原图矩形，左、上、右、下；不能包含另一条优惠。未知为空数组。'}
    if role == 'page_info' and subtask == 'READ_OFFERS':
        discount = schema['properties']['data']['properties']['discount']
        offer = discount['properties']['offers']['items']
        offer['properties'].update(evidence_bounds=bounds(), source_fragments={
            'type': 'array', 'items': {'type': 'string'}, 'maxItems': 20,
            'description': '同一优惠区域内逐字抄录的文字片段，包含金额、条件和状态；保留分行，不合并不同优惠。'})
        offer['required'] += ['evidence_bounds', 'source_fragments']
        discount['properties']['display_price'] = obj(amount_minor={**NI, 'minimum': 0}, label=NS,
            evidence_bounds=bounds(), source_fragments=arr(S))
        discount['properties']['display_price']['description'] = '当前详情展示价格，单位分；只截取对应金额与价格标签，未知为空。不是购物车已核验价。'
        discount['required'].append('display_price')
        for item in (offer, discount['properties']['display_price']):
            item['properties']['coordinate_space']={'type':'string','enum':['normalized_1000']}
            item['required'].append('coordinate_space')
            item['properties']['evidence_bounds']['items']['maximum']=1000
            item['properties']['evidence_bounds']['description']='当前图片 0..1000 归一化矩形：左、上、右、下；只包含本条事实，未知为空数组。'
    if role == 'evidence_reviewer' and subtask == 'verify_user_selection_in_cart':
        p = schema['properties']['data']['properties']
        p['configuration_supported']['description'] = '图1用户所选规格与图2目标购物车行规格一致；不使用初始列表配置替代图1。'
        p['quantity_supported']['description'] = '图1用户所选数量与图2目标行件数一致；不使用结算按钮行数。'
    if role == 'page_info' and subtask == 'CART_FACTS':
        cart = schema['properties']['data']['properties']['cart']
        cart['properties'].update(row_bounds=bounds(), checkbox_bounds=bounds(), quantity_bounds=bounds())
        cart['required'] += ['row_bounds', 'checkbox_bounds', 'quantity_bounds']
        cart['properties']['row_bounds']['description'] = '唯一目标商品行的原图矩形，含该行复选框、标题、规格和数量，不含店铺标题、其他商品或底栏。无法唯一定位时为空。'
        cart['properties']['checkbox_bounds']['description'] = '该商品行左侧圆形勾选控件的原图矩形；不是店铺勾选、全选或商品图片。未知为空。'
        cart['properties']['quantity_bounds']['description'] = '目标商品行数量数字的原图矩形，不是价格、规格容量或结算件数。未知为空。'
    return schema
