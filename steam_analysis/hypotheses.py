"""Kiểm định các giả thuyết H1-H5 về game Steam."""

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from .data import ALL_LANGUAGES_MIN, WEEKDAYS
from .ordinal import ordinal_design

PERIODS = ["2016-2019", "2020-2022", "2023-2025"]
PERIOD_EDGES = [2015, 2019, 2022, 2025]
WEEKEND = ["Saturday", "Sunday"]
LANGUAGE_CONTROLS = ["log_languages", "all_languages_declared"]
LANGUAGE_SUPPORT_EDGES = [0, 5, 10, 15, 20, 25, 30, 40, 99, 200]
MIN_BIN_EVENTS = 20


def _controls(design, weekday_columns):
    """Bỏ biến thứ và Education khỏi bộ biến kiểm soát.

    24 game Education vẫn ở trong mẫu. Không game nào thuộc nhóm High
    nên hệ số riêng của Education gây tách biệt hoàn toàn.
    """
    return design.drop(columns=[*weekday_columns, "genre_Education"])


def _fit_logit(high, design, label):
    design = design.loc[:, design.nunique() > 1].astype(float)
    model = sm.Logit(high, sm.add_constant(design, has_constant="add"))
    result = model.fit(disp=0, maxiter=200)
    if not result.mle_retvals["converged"]:
        raise RuntimeError(f"Hồi quy logistic không hội tụ ({label}).")
    return result


def _effect(high, design, hypothesis, spec, sample, term):
    result = _fit_logit(high, design, f"{hypothesis}/{spec}/{sample}")
    ci_low, ci_high = np.exp(result.conf_int().loc[term])
    return {
        "hypothesis": hypothesis,
        "spec": spec,
        "sample": sample,
        "term": term,
        "odds_ratio": np.exp(result.params[term]),
        "ci_low": ci_low,
        "ci_high": ci_high,
        "p_value": result.pvalues[term],
        "n": int(result.nobs),
        "n_high": int(high.sum()),
    }


def _interaction_test(high, controls, release, periods, name):
    base = pd.concat([release, periods, controls], axis=1)
    interactions = pd.DataFrame({
        f"{term}:{period}": release[term] * periods[period]
        for term in release
        for period in periods
    })
    full = pd.concat([base, interactions], axis=1)
    m0 = _fit_logit(high, base, f"{name}/M0")
    m1 = _fit_logit(high, full, f"{name}/M1")
    lr = 2 * (m1.llf - m0.llf)
    df = interactions.shape[1]
    return {"test": name, "lr": lr, "df": df, "p_value": stats.chi2.sf(lr, df)}


def _rates(high, *groups):
    rates = high.groupby(list(groups), observed=False).agg(
        n="size", n_high="sum"
    ).reset_index()
    rates["high_rate"] = rates.n_high / rates.n
    return rates


def _weekday_rates(high, weekday, period):
    weekday = pd.Series(
        pd.Categorical(weekday, categories=WEEKDAYS, ordered=True),
        index=high.index,
        name="weekday",
    )
    overall = _rates(high, weekday).assign(period="All")
    rates = pd.concat([overall, _rates(high, period, weekday)])
    rates["weekday_key"] = rates.weekday.cat.codes + 1
    return rates[
        ["period", "weekday", "weekday_key", "n", "n_high", "high_rate"]
    ]


def _language_bins(n_languages, high):
    counts = _rates(high, n_languages)
    rows = []
    lower = -1
    n = n_high = 0
    for count in counts.itertuples(index=False):
        n += count.n
        n_high += count.n_high
        if min(n_high, n - n_high) >= MIN_BIN_EVENTS:
            rows.append([lower, count.n_languages, n, n_high])
            lower = count.n_languages
            n = n_high = 0
    if not rows:
        raise ValueError("Không đủ game High và không High để chia nhóm.")
    if n:
        rows[-1][1] = counts.n_languages.iloc[-1]
        rows[-1][2] += n
        rows[-1][3] += n_high

    bins = pd.DataFrame(rows, columns=[
        "lower_exclusive", "upper_inclusive", "n", "n_high",
    ])
    bins.insert(0, "bin_label", [
        f"({lo},{hi}]" for lo, hi, _, _ in rows
    ])
    return bins


def _language_effects(high, controls, has_vi, n_languages):
    design = controls.drop(columns=LANGUAGE_CONTROLS).assign(has_vi=has_vi)
    effects = [_effect(high, design, "H2", "none", "All", "has_vi")]

    mask = n_languages.lt(ALL_LANGUAGES_MIN)
    sample = f"n_languages < {ALL_LANGUAGES_MIN}"
    high = high.loc[mask]
    design = design.loc[mask]
    n_languages = n_languages.loc[mask]
    bins = _language_bins(n_languages, high)
    groups = pd.cut(
        n_languages, [-1, *bins.upper_inclusive], labels=bins.bin_label
    )
    dummies = pd.get_dummies(groups, prefix="languages", drop_first=True)
    adaptive = pd.concat([design, dummies], axis=1)
    log_linear = design.assign(log_languages=np.log1p(n_languages))
    effects.extend([
        _effect(high, adaptive, "H2", "adaptive_bins", sample, "has_vi"),
        _effect(high, log_linear, "H2", "log_linear", sample, "has_vi"),
    ])
    return effects, bins


def _vi_support(high, has_vi, n_languages):
    edges = LANGUAGE_SUPPORT_EDGES
    labels = [f"({lo},{hi}]" for lo, hi in zip(edges, edges[1:])]
    bands = pd.cut(n_languages, edges, labels=labels).rename("languages_band")
    vi = has_vi.astype(pd.CategoricalDtype(categories=[0, 1]))
    return _rates(high, bands, vi).drop(columns="n_high")


def _review_correlations(games):
    owners_midpoint = (games.owners_min + games.owners_max) / 2
    tau = stats.kendalltau(games.total_reviews, owners_midpoint, variant="b")
    spearman = stats.spearmanr(games.total_reviews, owners_midpoint)
    return pd.DataFrame([
        {
            "x": "total_reviews",
            "y": "owners_midpoint",
            "method": method,
            "statistic": result.statistic,
            "p_value": result.pvalue,
            "n": len(games),
        }
        for method, result in [("kendall_tau_b", tau), ("spearman", spearman)]
    ])


def _day_effects(high, design, day_of_month):
    """Bài gốc dùng số người chơi SteamDB tháng thứ hai sau phát hành.

    Khác biệt kết quả có thể đến từ việc dùng owners làm biến kết quả.
    """
    return [
        _effect(high, design.assign(dom10=(day_of_month - 1) / 10),
                "H5", "dom10", "All", "dom10"),
        _effect(high, design.assign(first7=day_of_month.le(7)),
                "H5", "first7", "All", "first7"),
    ]


def run_hypotheses(games, output):
    """Xuất tám CSV và trả về các bảng cùng tỷ lệ High theo tiếng Việt."""
    high = games.high_popularity
    weekday = games.release_weekday
    weekend = weekday.isin(WEEKEND).rename("weekend")
    period = pd.cut(
        games.release_year, PERIOD_EDGES, labels=PERIODS
    ).rename("period")
    has_vi = games.languages.map(lambda labels: "Vietnamese" in labels)
    has_vi = has_vi.astype(int).rename("has_vi")
    day_of_month = pd.to_datetime(games.release_date).dt.day
    design = ordinal_design(games)
    weekday_columns = design.columns[design.columns.str.startswith("weekday_")]
    controls = _controls(design, weekday_columns)
    weekend_design = controls.assign(weekend=weekend)

    effects = [
        _effect(high, weekend_design, "H1", "weekend", "All", "weekend")
    ]
    for sample in PERIODS:
        mask = period.eq(sample)
        effects.append(_effect(
            high.loc[mask], weekend_design.loc[mask],
            "H4", "weekend", sample, "weekend",
        ))
    vi_effects, bins = _language_effects(
        high, controls, has_vi, games.n_languages
    )
    effects.extend(vi_effects)
    effects.extend(_day_effects(high, weekend_design, day_of_month))

    period_dummies = pd.get_dummies(period, drop_first=True, dtype=int)
    interactions = pd.DataFrame([
        _interaction_test(
            high, controls, weekend.astype(int).to_frame(), period_dummies,
            "weekend x period",
        ),
        _interaction_test(
            high, controls, design[weekday_columns], period_dummies,
            "weekday x period",
        ),
    ])
    day_band = pd.cut(
        day_of_month, [0, 10, 20, 31], labels=["1-10", "11-20", "21-31"]
    ).rename("day_band")
    reviews = games.groupby(
        ["owners", "owners_min"], as_index=False
    ).total_reviews.agg(n="size", median_reviews="median")
    tables = {
        "weekday_rates": _weekday_rates(high, weekday, period),
        "logit_effects": pd.DataFrame(effects),
        "interaction_tests": interactions,
        "vi_support": _vi_support(high, has_vi, games.n_languages),
        "language_bins": bins,
        "day_of_month_rates": _rates(high, day_band),
        "correlations": _review_correlations(games),
        "reviews_by_owners": reviews.sort_values("owners_min"),
    }
    folder = output / "hypotheses"
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(folder / f"{name}.csv", encoding="utf-8-sig", index=False)
    return {**tables, "vi_rates": _rates(high, has_vi)}
