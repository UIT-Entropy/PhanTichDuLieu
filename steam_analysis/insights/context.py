"""So sánh tỷ lệ đạt 100.000 owners theo ngày ra mắt và thông tin hỗ trợ tiếng Việt."""

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from statsmodels.genmod.families import Binomial

from ..config import CONTENT_GENRES
from ..audit.quality import regression_steps


def high_rates(games, group, flag):
    table = games.groupby([group, flag], observed=True).high_popularity.agg(
        games="size", high="sum", share="mean"
    )
    return table.reset_index()


class ReleaseAnalysis:
    """So sánh theo lịch ra mắt và ngôn ngữ rồi đối chiếu OR điều chỉnh."""

    def __init__(self, games):
        self.games = games

    def run(self):
        games = self.games
        day = pd.to_datetime(games.release_date).dt.dayofweek
        weekend = day.ge(5).rename("weekend")
        period = pd.cut(games.release_year, [2015, 2019, 2022, 2025],
                        labels=["2016–2019", "2020–2022", "2023–2025"]).rename("period")
        vi = games.languages.map(lambda names: "Vietnamese" in names).rename("vietnamese")
        count = games.languages.map(len)
        band = pd.cut(count, [-1, 9, 19, 29, float("inf")],
                      labels=["0–9", "10–19", "20–29", "30+"]).rename("languages")
        # Hai mẫu cùng yêu cầu có dữ liệu ngôn ngữ và tính năng.
        _, main = regression_steps(games)[-1]
        extended = games.loc[count > 0].dropna(subset=["has_coop", "has_multiplayer"])
        return {
            "context_odds": adjusted_rates(main, weekend, vi, band),
            "context_sensitivity": adjusted_rates(extended, weekend, vi, band),
            "release_period": high_rates(games, period, weekend),
            "localization": high_rates(games, band, vi),
            "localization_total": games.groupby(vi).high_popularity.agg(
                games="size", high="sum", share="mean"
            ).reset_index(),
        }


def genre_indicators(data):
    """Tạo biến 0/1 và đếm số game đạt ngưỡng ở mỗi phía của từng nhãn."""
    indicators = pd.DataFrame(index=data.index)
    counts = []
    for genre in CONTENT_GENRES:
        column = genre.replace(" ", "_")
        flag = data.content_genres.map(lambda values: int(genre in values))
        indicators[column] = flag
        high = data.groupby(flag).high_popularity.sum().reindex([0, 1], fill_value=0)
        counts.append([column, flag.sum(), high[0], high[1]])
    report = pd.DataFrame(counts, columns=["genre", "games", "high_without", "high_with"])
    report["include"] = (report.high_without > 0) & (report.high_with > 0)
    return indicators, report


def adjusted_rates(games, weekend, vi, band):
    """So sánh odds trong các nhóm có đủ dữ liệu về ngôn ngữ và tính năng."""
    data = games.copy()
    data["weekend"] = weekend.astype(int)
    data["vietnamese"] = vi.astype(int)
    data["band"] = band.loc[data.index].cat.remove_unused_categories()
    indicators, report = genre_indicators(data)
    data = data.join(indicators)
    controls = "C(release_year) + log_price + is_free + has_coop + has_multiplayer"
    for column in report.loc[report.include, "genre"]:
        controls += " + " + column

    formula = "high_popularity ~ weekend + vietnamese + C(band) + " + controls
    fit = smf.glm(formula, data=data, family=Binomial()).fit(cov_type="HC3")
    ci = np.exp(fit.conf_int())
    result = pd.DataFrame({"odds_ratio": np.exp(fit.params), "ci_low": ci[0], "ci_high": ci[1]})
    result["n"] = int(fit.nobs)
    result = result.loc[["weekend", "vietnamese"]].copy()
    # So sánh trước và sau điều chỉnh trên đúng cùng tập game.
    for variable in result.index:
        rates = data.groupby(variable).high_popularity.mean()
        result.loc[variable, "reference_share"] = rates[0]
        result.loc[variable, "exposed_share"] = rates[1]
        result.loc[variable, "crude_or"] = (rates[1] / (1 - rates[1])) / (rates[0] / (1 - rates[0]))
    return result.rename_axis("variable").reset_index()
