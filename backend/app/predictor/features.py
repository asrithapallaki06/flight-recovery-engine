"""Turn raw flight + weather rows into the numeric columns the model learns from.

The same function is used for training and for live predictions, so the model
always sees features built exactly the same way.
"""
import pandas as pd

# MONTH is left out on purpose: the model trains on earlier months and is tested on a
# later one it has never seen, so a month column only teaches it things that won't hold.
WEATHER_NOW = ["TEMP_F", "PRECIP_IN", "WIND_KT", "VIS_MI", "THUNDER"]
# Delays at a hub pile up after a storm passes, so recent hours matter as much as now.
WEATHER_HISTORY = ["THUNDER_LAST3H", "PRECIP_LAST3H", "WIND_MAX_LAST3H", "THUNDER_HOURS_TODAY"]
NUMERIC = ["HOUR", "DOW", "DISTANCE"] + WEATHER_NOW + WEATHER_HISTORY
CATEGORICAL = ["OP_CARRIER", "DEST"]


def add_weather_history(weather: pd.DataFrame) -> pd.DataFrame:
    """Add rolling weather columns to an hourly table with DATE and HOUR columns.

    Each row gets what happened in the 3 hours before it, and how many storm hours the
    day has had so far. Only past hours are used, so nothing leaks from the future.
    """
    w = weather.sort_values(["DATE", "HOUR"]).copy()
    by_day = w.groupby("DATE", sort=False)
    prev = lambda col, agg: by_day[col].transform(lambda s: s.shift(1).rolling(3, min_periods=1).agg(agg))
    w["THUNDER_LAST3H"] = prev("THUNDER", "max").fillna(0)
    w["PRECIP_LAST3H"] = prev("PRECIP_IN", "sum").fillna(0)
    w["WIND_MAX_LAST3H"] = prev("WIND_KT", "max").fillna(w["WIND_KT"])
    w["THUNDER_HOURS_TODAY"] = by_day["THUNDER"].cumsum()
    return w


def build_features(df: pd.DataFrame, categories: dict | None = None) -> tuple[pd.DataFrame, dict]:
    """Return (feature table, category lists).

    Pass the category lists saved at training time when predicting, so a
    carrier or airport always maps to the same column.
    """
    out = df.copy()
    dates = pd.to_datetime(out["FL_DATE"])
    out["DOW"] = dates.dt.dayofweek
    if categories is None:
        categories = {col: sorted(out[col].astype(str).unique()) for col in CATEGORICAL}
    for col in CATEGORICAL:
        out[col] = pd.Categorical(out[col].astype(str), categories=categories[col])
    X = pd.get_dummies(out[NUMERIC + CATEGORICAL], columns=CATEGORICAL, dtype=int)
    return X, categories
