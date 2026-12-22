"""Sơ đồ phương pháp và các lượt đánh giá theo năm phát hành."""

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from ..config import FIRST_YEAR, LAST_YEAR
from ..modeling.splits import test_split, time_folds


def analysis_flow():
    """Chỉ dùng các năm trước tập test để kiểm chứng lựa chọn đầu vào."""
    fig, ax = plt.subplots(figsize=(12, 4.45))
    ax.set(xlim=(0, 12), ylim=(0, 4.45))
    ax.axis("off")

    def box(x, y, title, detail):
        ax.add_patch(Rectangle((x - 1.76, y - .68), 3.52, 1.36,
                               facecolor="#f4f8fc", edgecolor="#38638a"))
        ax.text(x, y+.36, title, ha="center", va="center", weight="bold", size=14)
        ax.text(x, y-.19, detail, ha="center", va="center", size=13)

    def arrow(start, end):
        ax.annotate("", xy=end, xytext=start,
                    arrowprops=dict(arrowstyle="-|>", color="#38638a", lw=1.7))

    box(1.85, 3.65, "Kế hoạch phát hành", "Ngày ra mắt và chi phí dịch\nDự kiến mức phổ biến")
    box(6, 3.65, "EDA trên 20.415 game", "Dữ liệu thiếu, trùng lặp\nPhân bố giá và owners")
    box(10.15, 3.65, "So sánh các nhóm", "Hồi quy logistic có điều chỉnh\nĐề xuất thử nghiệm cho studio")
    box(1.85, 1.65, "Tiền xử lý", "Tạo đặc trưng từ thông tin\ntrên Steam Store")
    box(6, 1.65, "Validation 2020–2023", "Thử bỏ từng nhóm biến\nSo sánh cách chọn tham số")
    box(10.15, 1.65, "Test 2024–2025", "Đếm lỗi theo giá, thể loại\nvà năm phát hành")
    for y in [3.65, 1.65]:
        arrow((3.61, y), (4.24, y))
        arrow((7.76, y), (8.39, y))
    ax.plot([6, 6, 1.85], [2.97, 2.65, 2.65], color="#38638a", lw=1.7)
    arrow((1.85, 2.65), (1.85, 2.33))
    ax.plot([6, 6, 1.85], [.97, .32, .32], color="#067870", lw=1.7)
    ax.annotate("", xy=(1.85, .97), xytext=(1.85, .32),
                arrowprops=dict(arrowstyle="-|>", color="#067870", lw=1.7))
    ax.text(3.94, .46, "Đối chiếu lại đặc trưng", ha="center", color="#067870", size=13)
    fig.subplots_adjust(0, 0, 1, 1)
    return fig


def temporal_flow(games):
    fig, ax = plt.subplots(figsize=(12, 4))
    years = list(range(FIRST_YEAR, LAST_YEAR + 1))
    rows = []
    for year, past, future in time_folds(games):
        rows.append((f"CV {year}", past, future))
    train, test = test_split(games)
    rows.append(("Test", train, test))

    for i, (name, past, future) in enumerate(rows):
        tune = past.release_year.max()
        start = past.release_year.min()
        end = future.release_year.max()
        ax.barh(i, tune - start, left=start - .5, color="#c5daed")
        ax.barh(i, 1, left=tune - .5, color="#ffcf86")
        ax.barh(i, end - tune, left=tune + .5, color="#255880")
        ax.text((start + tune - 1) / 2, i, "Train", ha="center", va="center")
        ax.text(tune, i, "Tune", ha="center", va="center")
        ax.text((tune + 1 + end) / 2, i, name, color="white", ha="center", va="center")
        ax.text(2026.6, i, f"{len(past):,}".replace(",", "."), ha="center", va="center")
        ax.text(2028, i, f"{len(future):,}".replace(",", "."), ha="center", va="center")

    ax.set_xticks(years + [2026.6, 2028], years + ["Học lại", "Chấm"])
    ax.xaxis.tick_top()
    ax.set(xlim=(2015.5, 2028.7), ylim=(4.55, -.55), yticks=[])
    ax.tick_params(length=0, labelsize=12)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.text(2015.5, 5.1, "Chọn tham số trên Tune → học lại Pipeline trên Train + Tune → chấm trên phần màu xanh đậm.",
            fontsize=13)
    fig.subplots_adjust(.01, .14, .99, .9)
    return fig


def model_flow(games):
    """Hai nhánh biến đầu vào và nhãn đích của bài toán phân loại."""
    from matplotlib.patches import Circle, Ellipse, Polygon
    from ..modeling.store_features import NUMBER_COLUMNS, StoreFeatures

    train, _ = test_split(games)
    features = StoreFeatures().fit(train)
    numeric = len(NUMBER_COLUMNS)
    binary = sum(len(enc.classes_) for enc in features.encoders_.values())

    fig, ax = plt.subplots(figsize=(16, 5.9))
    fig.subplots_adjust(0, 0, 1, 1)
    ax.set(xlim=(0, 16), ylim=(0, 5.9))
    ax.axis("off")
    blue, light, ink = "#205b9b", "#d6e9f9", "#16334f"
    teal, line = "#067870", "#67829b"

    def label(x, y, title, detail):
        ax.text(x, y-.84, title, ha="center", weight="bold", size=17, color=ink)
        ax.text(x, y-1.21, detail, ha="center", size=14, color="#445c72")

    def arrow(x, y, end, color=line):
        ax.annotate("", xy=(end, y), xytext=(x, y),
                    arrowprops=dict(arrowstyle="-|>", color=color, lw=2, mutation_scale=16))

    # Nối các nhánh trước khi vẽ biểu tượng.
    mid, top, low = 3.56, 5.15, 2.16
    arrow(1.77, mid, 2.62)
    for start, fork, end in [(3.86, 4.4, 5.35), (9.3, 10.07, 11.02)]:
        ax.plot([start, fork], [mid, mid], color=line, lw=2)
        ax.plot([fork, fork], [low, top], color=line, lw=2)
        for y in (top, low):
            arrow(fork, y, end)
    for start, fork, end in [(6.77, 7.38, 8.0), (12.59, 13.25, 14.06)]:
        for y in (top, low):
            ax.plot([start, fork], [y, y], color=line, lw=2)
        ax.plot([fork, fork], [low, top], color=line, lw=2)
        arrow(fork, mid, end)
    ax.plot([3.24, 3.24, 10.07, 10.07], [2.09, .36, .36, low],
            lw=1.8, color=teal, linestyle="--")
    ax.annotate("", xy=(10.07, low), xytext=(10.07, low-.42),
                arrowprops=dict(arrowstyle="-|>", color=teal, lw=2, mutation_scale=15))
    ax.text(6.65, .36, "Nhãn y từ khoảng owners", ha="center", va="center",
            size=15, weight="bold", color=teal, backgroundcolor="white")

    # Kho dữ liệu và phễu xử lý.
    for dy in (-.43, -.14, .15):
        ax.add_patch(Ellipse((1.06, mid+dy), 1.05, .32, fc=light, ec=blue, lw=2))
        ax.add_patch(Rectangle((.535, mid+dy), 1.05, .3, fc=light))
    for x in (.535, 1.585):
        ax.plot([x, x], [mid-.43, mid+.45], color=blue, lw=2)
    ax.add_patch(Ellipse((1.06, mid+.45), 1.05, .32, fc=light, ec=blue, lw=2))
    label(1.06, mid, "Data.csv", "20.415 game")
    funnel = [(2.7, 4), (3.78, 4), (3.78, 3.81), (3.38, 3.37),
              (3.38, 3.09), (3.10, 2.98), (3.10, 3.37), (2.7, 3.81)]
    ax.add_patch(Polygon(funnel, fc=light, ec=blue, lw=2.5, joinstyle="round"))
    label(3.24, mid, "Tiền xử lý", "Kiểm tra, đổi kiểu")

    # Các thanh điều chỉnh và bảng nhãn nhị phân.
    for dy, x in [(.35, 5.81), (0, 6.36), (-.35, 5.99)]:
        ax.plot([5.55, 6.59], [top+dy]*2, color=blue, lw=3)
        ax.add_patch(Circle((x, top+dy), .102, fc=light, ec=blue, lw=2, zorder=3))
    label(6.07, top, "Chuẩn hóa", f"{numeric} biến số")
    for i, row in enumerate(["101", "010", "110"]):
        for j, digit in enumerate(row):
            ax.text(5.73+j*.34, low+.34-i*.34, digit, color=blue, weight="bold",
                    ha="center", va="center", size=19)
    label(6.07, low, "Mã hóa", f"{binary} cột nhãn")
    for i in range(3):
        for j in range(4):
            ax.add_patch(Rectangle((8.11+j*.28, mid+.15-i*.31), .24, .27,
                                   fc=blue if j == 0 or i == j else light))
    label(8.65, mid, "Tạo đặc trưng", f"Ma trận X · {numeric+binary} cột")

    # Cây phân loại và mạng nơ-ron.
    tree = [(11.8, top+.45), (11.45, top), (12.15, top),
            (11.21, top-.44), (11.68, top-.44), (12.15, top-.44)]
    for i, j in [(0, 1), (0, 2), (1, 3), (1, 4), (2, 5)]:
        ax.plot(*zip(tree[i], tree[j]), color=blue, lw=2)
    for point in tree:
        ax.add_patch(Circle(point, .10, fc=light, ec=blue, lw=2, zorder=3))
    label(11.8, top, "ML", "4 mô hình")
    layers = [[(11.23, low+d) for d in (-.27, .27)],
              [(11.8, low+d) for d in (-.48, 0, .48)],
              [(12.37, low+d) for d in (-.27, .27)]]
    for left, right in zip(layers, layers[1:]):
        for a in left:
            for b in right:
                ax.plot(*zip(a, b), color=blue, lw=1.6)
    for layer in layers:
        for point in layer:
            ax.add_patch(Circle(point, .1, fc=light, ec=blue, lw=2, zorder=3))
    label(11.8, low, "DL", "3 mạng nơ-ron")
    ax.bar([14.44, 14.82, 15.2], [.49, .78, 1.09], bottom=mid-.5,
           width=.28, color=teal)
    label(14.82, mid, "Đánh giá", "F1-macro, recall")
    return fig


if __name__ == "__main__":
    from ..config import DEFAULT_DATA, DEFAULT_OUTPUT
    from ..data import load_games

    folder = DEFAULT_OUTPUT / "figures"
    folder.mkdir(parents=True, exist_ok=True)
    analysis_flow().savefig(folder / "analysis_flow.png", dpi=200)
    games = load_games(DEFAULT_DATA)
    model_flow(games).savefig(folder / "model_flow.png", dpi=200)
    temporal_flow(games).savefig(folder / "temporal_flow.png", dpi=200)
