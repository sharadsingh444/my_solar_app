"""Stand-in usage history for a live forecast when the meter has no recent readings.

The model predicts each hour from the previous 24 h and 7 days of real consumption (lag/rolling
features). When the stored readings are old (e.g. the 2023 dataset), there is no real recent week.
We then take the latest complete 168-hour week of stored readings whose last hour falls on the same
weekday and hour as the hour before the forecast starts, and place it immediately before the
forecast start. Only the consumption values are reused; the future weather is the live Open-Meteo
forecast. The response states this openly, so the result is never presented as using real recent
readings.
"""
import pandas as pd

HOURS = 168


def stand_in_history(df, start):
    """Return (history, source) where history is 168 consecutive hours ending at start - 1 h."""
    data = df[['timestamp', 'consumption_kwh']].dropna().sort_values('timestamp').reset_index(drop=True)
    if len(data) < HOURS:
        raise ValueError('Live forecast needs at least 168 stored hourly readings.')
    target = start - pd.Timedelta(hours=1)
    ts = data.timestamp
    step_ok = ts.diff().eq(pd.Timedelta(hours=1))
    # run[i] = number of consecutive hours ending at row i
    run = step_ok.astype(int).groupby((~step_ok).cumsum()).cumsum() + 1
    candidates = data.index[(run >= HOURS) & (ts.dt.dayofweek == target.dayofweek) & (ts.dt.hour == target.hour)]
    if not len(candidates):
        raise ValueError('No complete stored week of readings is available to use as stand-in history.')
    end = candidates[-1]
    window = data.iloc[end - HOURS + 1:end + 1].copy()
    source = {
        'kind': 'stand_in',
        'from': window.timestamp.iloc[0].isoformat(),
        'to': window.timestamp.iloc[-1].isoformat(),
        'latest_stored_hour': ts.iloc[-1].isoformat(),
        'note': ('No recent meter readings are stored, so the usage history is the latest complete stored week '
                 f'({window.timestamp.iloc[0]:%d %b %Y} – {window.timestamp.iloc[-1]:%d %b %Y}, same weekday alignment). '
                 'Weather and solar come from the live Open-Meteo forecast; predicted usage reflects the habits in that stored week.'),
    }
    window['timestamp'] = pd.date_range(end=target, periods=HOURS, freq='h')
    return window, source
