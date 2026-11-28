import pandas as pd
from src.solar import energy_balance
from src.bill import charge
from src.features import make_features

def test_solar():
    df = pd.DataFrame({'radiation':[0,1000],'consumption_kwh':[1,1]})
    r = energy_balance(df,3,.8)
    assert r.grid_kwh.tolist()==[1,0]
    assert abs(r.export_kwh.iloc[1]-1.4)<1e-9

def test_bill():
    tariff={'slabs':[{'up_to':100,'rate':4},{'up_to':200,'rate':5},{'up_to':None,'rate':6}],'fixed_monthly':0}
    assert charge(250,tariff)==1200

def test_features():
    df=pd.DataFrame({'timestamp':pd.date_range('2025-01-01',periods=200,freq='h'),'consumption_kwh':range(200)})
    r=make_features(df)
    assert r.lag_24.iloc[168]==144
    assert r.rolling_24.iloc[168]==155.5

def test_tariff_selection():
    from src.tariffs import tariff_for
    t = tariff_for('rural', 3)
    assert t['fixed_monthly'] == 270 and t['slabs'][0]['rate'] == 3.35
    assert charge(120, tariff_for('urban', 2)) == 100*5.5 + 20*5.5 + 220
    import pytest
    with pytest.raises(ValueError):
        tariff_for('urban', 1)
