import matplotlib.pyplot as plt


def save(fig, folder, name):
    fig.tight_layout()
    fig.savefig(folder / f"{name}.png", dpi=200)
    plt.close(fig)
