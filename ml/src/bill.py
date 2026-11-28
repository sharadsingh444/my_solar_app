from .config import CFG

def charge(units, tariff):
    if units < 0:
        raise ValueError('Units must be nonnegative.')
    total, previous = 0.0, 0.0
    for slab in tariff['slabs']:
        upper = slab['up_to']
        if upper is not None and upper <= previous or slab['rate'] < 0:
            raise ValueError('Invalid tariff slab.')
        used = max(0, units-previous) if upper is None else max(0,min(units,upper)-previous)
        total += used * slab['rate']
        if upper is None or units <= upper:
            return total + tariff['fixed_monthly']
        previous = upper
    raise ValueError('Tariff does not cover consumption.')

def estimate_monthly(consumption, grid, exported=0, tariff=None):
    tariff = tariff or CFG['tariff']
    before = charge(consumption,tariff)
    after = max(0,charge(grid,tariff)-exported*tariff.get('export_rate',0))
    return {'tariff':tariff['name'],'slabs':tariff['slabs'],'fixed_monthly':tariff['fixed_monthly'],'without_solar':round(before,2),'with_solar':round(after,2),'savings':round(before-after,2),'note':'Monthly energy and fixed charges only; actual taxes, subsidies and net-metering rules require verified tariff configuration.'}
