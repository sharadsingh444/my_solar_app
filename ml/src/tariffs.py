"""UPPCL FY 2026-27 domestic (LMV-1) non-lifeline base tariffs, selectable at request time."""
SOURCE = 'https://www.uprvunl.org/sites/default/files/Public%20Notice/Letter_No.%20276-with-all-attachment-06.07.2026.pdf'
CATEGORIES = {
    'urban': {'code': 'LMV-1(c)(2)', 'fixed_rate_per_kw': 110, 'rates': [5.5, 5.5, 6, 6.5]},
    'rural': {'code': 'LMV-1(a)(2)', 'fixed_rate_per_kw': 90, 'rates': [3.35, 3.85, 5, 5.5]},
}
SLAB_LIMITS = [100, 150, 300, None]
MIN_LOAD_KW, MAX_LOAD_KW = 2, 20


def tariff_for(category, load):
    """Tariff dict for a category and whole-kW contracted load (non-lifeline, >= 2 kW)."""
    if category not in CATEGORIES:
        raise ValueError(f'category must be one of {sorted(CATEGORIES)}')
    if load != int(load) or not MIN_LOAD_KW <= load <= MAX_LOAD_KW:
        raise ValueError(f'Contracted load must be a whole number from {MIN_LOAD_KW} to {MAX_LOAD_KW} kW (non-lifeline).')
    load = int(load)
    c = CATEGORIES[category]
    return {'name': f"UPPCL FY 2026-27 {c['code']} {category} non-lifeline; {load:g} kW; base charges only",
            'slabs': [{'up_to': limit, 'rate': rate} for limit, rate in zip(SLAB_LIMITS, c['rates'])],
            'fixed_monthly': c['fixed_rate_per_kw'] * load, 'export_rate': 0,
            'contracted_load_kw': load, 'fixed_rate_per_kw': c['fixed_rate_per_kw'],
            'category': c['code'], 'source': SOURCE,
            'note': 'No export credit assumed. Excludes duties, FPPAS, rebates and other adjustments.'}


def options():
    """Selectable categories and load range, for the UI and API consumers."""
    return {'categories': [{'id': k, 'code': v['code'], 'fixed_rate_per_kw': v['fixed_rate_per_kw'],
                            'slabs': [{'up_to': l, 'rate': r} for l, r in zip(SLAB_LIMITS, v['rates'])]}
                           for k, v in CATEGORIES.items()],
            'contracted_load_kw': {'min': MIN_LOAD_KW, 'max': MAX_LOAD_KW, 'step': 1},
            'source': SOURCE}
