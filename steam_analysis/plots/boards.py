"""Các trang dashboard dùng lại biểu đồ Matplotlib từ cùng bộ kết quả."""

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

from . import panels
from .diagnostics import diagnostic_boards


def number(x):
    return f"{int(x):,}".replace(",", ".")


def compose(folder, charts, filename, title, scope, metrics, images, note):
    fig = plt.figure(figsize=(16, 9), facecolor="white")
    fig.text(.03, .937, title, fontsize=23, weight="bold", color=panels.INK)
    fig.text(.97, .94, scope, ha="right", fontsize=13, color=panels.GRAY)
    fig.add_artist(Rectangle((.03, .788), .94, .112, color="#edf4fa", lw=0))
    for i, (label, score, context) in enumerate(metrics):
        x = .045 + i * .31
        if i:
            fig.add_artist(Line2D([x-.012]*2, [.805, .882], color="#c6d6e4"))
        fig.text(x, .858, label, size=13, color=panels.INK)
        result = fig.text(x, .805, score, size=23, weight="bold", color=panels.BLUE)
        right = result.get_window_extent().transformed(fig.transFigure.inverted()).x1
        fig.text(right+.01, .81, context, size=12, color=panels.GRAY)

    grid = fig.add_gridspec(2, 2, left=.03, right=.97, top=.754, bottom=.069,
                            height_ratios=[1.18, 1], hspace=.16, wspace=.055)
    slots = [grid[0, 0], grid[0, 1], grid[1, :]]
    for slot, name in zip(slots, images):
        ax = fig.add_subplot(slot)
        ax.imshow(plt.imread(charts / (name + ".png")), aspect="auto")
        ax.axis("off")
    for y in (.405, .061):
        fig.add_artist(Line2D([.03, .97], [y, y], color="#d4dfe8", lw=1))
    fig.text(.032, .022, note, fontsize=12, color=panels.GRAY)
    fig.savefig(folder / (filename + ".png"), dpi=150)
    plt.close(fig)


def export_boards(results, folder):
    folder.mkdir(exist_ok=True, parents=True)
    charts = results / "panels"
    charts.mkdir(exist_ok=True, parents=True)
    totals = panels.overview(results, charts)
    compose(folder, charts, "eda", "Độ phổ biến của game trên Steam", "SteamSpy và Steam Store   /   2016–2025", [
        ("Game trong mẫu", number(totals.sum()), "10 năm phát hành"),
        ("Đạt từ 100.000 owners", number(totals.High), "game nhóm cao"),
        ("Tỷ lệ nhóm cao", panels.value(100*totals.High/totals.sum(), 2)+"%", "trên toàn mẫu")],
        ["tiers", "years", "genres"],
        "Owners là số tài khoản sở hữu game do SteamSpy ước tính. Mỗi game có thể thuộc nhiều thể loại.")

    days, langs, odds = panels.insights(results, charts)
    def shares(table, flag):
        groups = table.groupby(flag)[["high", "games"]].sum()
        rates = groups.high / groups.games * 100
        return panels.value(rates[True]) + "%", panels.value(rates[False]) + "%"

    weekend, weekday = shares(days, "weekend")
    vietnamese, other = shares(langs, "vietnamese")
    without_vi = langs.loc[(langs.languages == "30+") & ~langs.vietnamese, "games"].sum()
    compose(folder, charts, "insights", "Lịch ra mắt và hỗ trợ tiếng Việt", "Tỷ lệ đạt từ 100.000 owners   /   2016–2025", [
        ("Ra mắt cuối tuần", weekend, weekday + " ngày thường"),
        ("Có ghi hỗ trợ tiếng Việt", vietnamese, other + " không ghi"),
        ("Mẫu hồi quy", number(odds.n.iloc[0]), "trong " + number(days.games.sum()) + " game")],
        ["release", "languages", "odds"],
        f"Vạch đứt đánh dấu OR = 1. Trong nhóm hỗ trợ từ 30 ngôn ngữ, chỉ {number(without_vi)} game không ghi tiếng Việt.")

    cv, test = panels.models(results, charts)
    sign = "+" if test.difference > 0 else ""
    conclusion = "chứa 0" if test.ci_low <= 0 <= test.ci_high else "không chứa 0"
    compose(folder, charts, "models", "Phân loại ba nhóm owners", "F1-macro   /   Đánh giá theo năm phát hành", [
        ("Trung bình cao nhất · 2020–2023", panels.value(cv.mean_f1.iloc[0],3), cv.model.iloc[0]),
        ("MLP · Test 2024–2025", panels.value(test.mlp_f1,3), "F1-macro"),
        ("Logistic Regression · Test 2024–2025", panels.value(test.logistic_f1,3), "F1-macro")],
        ["ranking", "scores", "test"],
        "Chênh lệch F1-macro trên tập test (MLP trừ Logistic Regression)   " + sign + panels.value(test.difference,5)
        + "      KTC 95%  [" + panels.value(test.ci_low,3) + " đến " + panels.value(test.ci_high,3) + f"]      Khoảng tin cậy {conclusion}.")
    diagnostic_boards(results, folder, charts, compose)
