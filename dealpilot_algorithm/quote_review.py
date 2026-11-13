"""User-facing explanations for blocked cart reviews; never changes eligibility."""


def cart_review_feedback(cart, review):
    evidence = review.get('data') or {}
    conflicts = list(dict.fromkeys(review.get('conflicts') or []))
    missing = list(dict.fromkeys(review.get('missing_fields') or []))
    issues = list(dict.fromkeys(evidence.get('issues') or []))
    category = ('CONFLICT' if conflicts or evidence.get('verdict') == 'CONFLICT' else
                'INSUFFICIENT' if evidence.get('verdict') == 'INSUFFICIENT' else 'UNCONFIRMED')
    headline = {'CONFLICT': '当前报价存在待核对的冲突。',
                'INSUFFICIENT': '当前报价证据不足，需补充信息后重新复核。',
                'UNCONFIRMED': '当前报价尚未通过复核，需确认以下信息。'}[category]
    confirmed = []
    if cart.get('target_found') and evidence.get('target_identity_supported'):
        confirmed.append('目标商品身份已确认')
    if cart.get('selected_target_only') and cart.get('selected_count') == 1 and evidence.get('selected_target_only'):
        confirmed.append('仅勾选目标商品')
    quantity, total = cart.get('quantity'), cart.get('total_minor')
    if type(quantity) is int and quantity > 0 and evidence.get('quantity_supported'):
        confirmed.append('数量 %s 件' % quantity)
    if type(total) is int and total >= 0 and evidence.get('total_supported'):
        confirmed.append('购物车合计 ¥%s.%02d' % (format(total // 100, ','), total % 100))
    # Prefer the reviewer's specific explanation. Only fill gaps when no reason
    # was supplied; a failed check must not invent conflicts or missing totals.
    if not (issues or missing or conflicts):
        checks = (('target_identity_supported', '目标商品身份尚未证实'),
                  ('configuration_supported', '完整配置尚未核实'),
                  ('quantity_supported', '数量尚未获得证据支持'),
                  ('total_supported', '购物车合计尚未获得证据支持'),
                  ('selected_target_only', '仅勾选目标商品尚未证实'))
        issues = [message for key, message in checks if not evidence.get(key)]
        if type(total) is not int or total < 0:
            issues.append('购物车合计尚未读到有效金额')
        if not issues:
            issues = ['复核未通过，暂未返回具体原因，请继续重新复核。']
    next_step = ('请在手机上核对并处理上述冲突' if category == 'CONFLICT' else '请在手机上展示待核实信息')
    next_step += '，并在补充说明中写明确认结果或本次商品要求，再继续重新截图复核。当前草稿不会用于平台切换或最终报价。'
    return {'category': category, 'headline': headline, 'summary': review.get('summary') or '',
            'confirmed_facts': confirmed, 'issues': issues, 'missing_fields': missing,
            'conflicts': conflicts, 'next_step': next_step}


def cart_review_instructions(feedback):
    parts = [feedback['headline']]
    for key, label in (('confirmed_facts', '已确认'), ('issues', '复核说明'),
                       ('missing_fields', '待补证据'), ('conflicts', '冲突详情')):
        if feedback[key]:
            parts.append(label + '：' + '；'.join(feedback[key]) + '。')
    parts.append(feedback['next_step'])
    return '\n'.join(parts)
