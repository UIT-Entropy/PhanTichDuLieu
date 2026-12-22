import matplotlib.pyplot as plt

from ..config import MIN_GENRE_GAMES, TIERS
from .style import save


def plot_price(games, folder):
    paid = games.loc[games.is_free.eq(0)]
    prices = [paid.loc[paid.tier.eq(tier), "log_price"] for tier in TIERS]
    fig, ax = plt.subplots(figsize=(6, 3.3))
    ax.boxplot(prices, tick_labels=["Thấp", "Trung bình", "Cao"])
    ax.set(xlabel="Nhóm owners", ylabel="ln(1 + giá niêm yết USD)")
    save(fig, folder, "insight_1_price")


def plot_market(market, folder):
    shown = market.loc[market.games.ge(MIN_GENRE_GAMES)]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.scatter(shown.games, shown.high_share * 100)
    # Action và Adventure có quy mô và tỷ lệ gần trùng nhau.
    offsets = {"Action": (4, -12), "Racing": (4, -12), "Indie": (-32, 4),
               "Simulation": (4, -10)}
    for row in shown.itertuples():
        name = row.content_genres
        ax.annotate(name, (row.games, row.high_share * 100),
                    xytext=offsets.get(name, (4, 4)), textcoords="offset points")
    ax.set(xlabel="Số game trong mẫu", ylabel="Tỷ lệ nhóm cao (%)")
    ax.margins(y=.15)
    save(fig, folder, "insight_2_market")


def plot_insights(games, tables, folder):
    plot_price(games, folder)
    plot_market(tables["market_by_genre"], folder)
