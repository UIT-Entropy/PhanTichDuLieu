"""Tổng hợp điểm theo năm và đối chiếu khi bỏ ReLU hoặc cả hai lớp ẩn."""

from .architectures import NETWORKS


def summarize(folds):
    summary = folds.groupby("model").agg(mean_f1=("macro_f1", "mean"), sd=("macro_f1", "std"),
        worst_f1=("macro_f1", "min"), recall_high=("recall_high", "mean"))
    summary = summary.sort_values(["mean_f1", "sd"], ascending=[False, True])
    return summary


def save_comparisons(folds, output):
    networks = folds[folds.model.isin(NETWORKS)]
    networks.to_csv(output / "dl_folds.csv", index=False)
    summarize(networks).to_csv(output / "dl_summary.csv")

    scores = folds.pivot(index="year", columns="model", values="macro_f1")
    study = scores[["MLP", "No ReLU", "Linear"]].copy()
    study["gain_relu"] = study["MLP"] - study["No ReLU"]
    study.loc["Mean"] = study.mean()
    study.to_csv(output / "ablation.csv")
