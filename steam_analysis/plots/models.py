import matplotlib.pyplot as plt
from sklearn.metrics import ConfusionMatrixDisplay

from ..config import TIERS
from .style import save


def plot_models(predictions, history, folder):
    fig, ax = plt.subplots(figsize=(4.5, 4))
    ConfusionMatrixDisplay.from_predictions(
        predictions.tier, predictions.predicted, labels=TIERS, normalize="true",
        display_labels=["Thấp", "Trung bình", "Cao"], values_format=".1%",
        ax=ax, colorbar=False, cmap="Blues"
    )
    ax.set(xlabel="Dự đoán", ylabel="Thực tế")
    save(fig, folder, "confusion_matrix")

    fig, ax = plt.subplots(figsize=(6, 3.5))
    history.plot(x="epoch", y="validation_macro_f1", ax=ax, legend=False)
    ax.set(xlabel="Epoch", ylabel="F1-macro trên validation 2023")
    save(fig, folder, "mlp_validation")
