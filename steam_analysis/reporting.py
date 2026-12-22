"""Ghi các bảng phân tích và bản tóm tắt kết quả."""

import json

import pandas as pd


def save_analysis_tables(tables, output):
    indexed = {"year_by_tier", "price_by_tier"}
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", index=name in indexed, encoding="utf-8-sig")


def write_summary(games, tables, output):
    odds = tables["context_odds"].set_index("variable")
    sensitivity = tables["context_sensitivity"].set_index("variable")
    price = tables["statistical_tests"].iloc[0]
    screening = pd.read_csv(output / "screening.csv")
    metrics = pd.read_csv(output / "studio_metrics.csv").iloc[0]
    scores = pd.read_csv(output / "test_comparison.csv").iloc[0]
    lines = ["# Kết quả phân tích Steam", f"{len(games):,} game trong mẫu mô tả."]
    for key, label in [("weekend", "Cuối tuần"), ("vietnamese", "Tiếng Việt")]:
        row = odds.loc[key]
        lines.append(f"- {label} so với nhóm đối chiếu, OR = {row.odds_ratio:.2f} "
                     f"(KTC 95% từ {row.ci_low:.2f} đến {row.ci_high:.2f}, n = {row.n:.0f}).")
        extra = sensitivity.loc[key]
        lines.append("  Khi giữ cả game có từ 30 ngôn ngữ, "
                     f"OR = {extra.odds_ratio:.2f} (KTC 95% từ {extra.ci_low:.2f} đến {extra.ci_high:.2f}, n = {extra.n:.0f}).")
    lines.append(f"- Độ lệch giá của {price.n} game trả phí giảm từ {price.skew_price:.2f} "
                 f"xuống {price.skew_log_price:.2f} sau khi lấy ln(1 + giá).")
    lines.append(f"- Tỷ lệ nhóm cao là {scores.train_high / scores.train:.2%} trên train và "
                 f"{scores.high_games / scores.test:.2%} trên test. Owners ghi nhận lúc thu thập.")
    lines.append(f"- MLP học lại trong {metrics.epochs} epoch.")
    for row in screening.itertuples():
        lines.append(f"- {row.model} giữ {row.rule} gồm {row.kept} game, "
                     f"bỏ sót {row.missed}/{scores.high_games:.0f} game nhóm cao ({row.miss_rate:.1%}).")
    lines.append(f"- F1-macro trên test của MLP là {scores.mlp_f1:.3f}, "
                 f"của Logistic Regression là {scores.logistic_f1:.3f}.")
    lines.append("Các liên hệ trong mẫu chưa xác định tác động của việc đổi ngày hoặc thêm bản dịch.")
    (output / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def save_workbook_data(output):
    """Chuyển các bảng tổng hợp sang JSON để Excel dùng đúng số liệu của pipeline."""
    tables = {}
    for name in [
        "eligibility", "quality", "sample_flow", "release_period", "localization",
        "context_odds", "year_by_tier", "cv_summary", "cv_folds", "ablation",
        "test_comparison", "studio_metrics", "input_summary", "required_fields", "input_fields",
    ]:
        frame = pd.read_csv(output / f"{name}.csv")
        tables[name] = json.loads(frame.to_json(orient="records"))
    (output / "workbook.json").write_text(json.dumps(tables, ensure_ascii=False), encoding="utf-8")
