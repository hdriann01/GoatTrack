"""Grafik yang ditampilkan notebook dan disimpan sebagai PNG."""

import matplotlib.pyplot as plt
import numpy as np
from IPython.display import Image, display

from goattrack_dataset import LABELS


MODEL_COLORS = ["#6A7D90", "#07796D"]
METRIC_LABELS = {
    "accuracy": "Akurasi", "balanced_accuracy": "Balanced accuracy",
    "macro_precision": "Macro-precision", "macro_recall": "Macro-recall",
    "macro_f1": "Macro-F1", "classification_mAP": "mAP",
}
SHORT_LABELS = ["Makan/\nMerumput", *LABELS[1:]]


def finish(fig, output, filename):
    path = output / filename
    fig.savefig(path, dpi=190, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    display(Image(filename=str(path), width=960))


def label_distribution(support, output):
    ax = support.plot.bar(figsize=(11, 4), color=["#146B7F", "#37A5A0", "#6F659F", "#BA8D47", "#AB5667"])
    ax.set(title="Jumlah window latih Kamminga 2017 per kambing dan aktivitas",
           xlabel="Kambing", ylabel="Jumlah window")
    ax.tick_params(axis="x", rotation=0)
    ax.legend(title="Aktivitas")
    ax.grid(axis="y", alpha=0.22)
    finish(ax.figure, output, "distribusi_data_latih.png")


def validation_chart(trials, output):
    names = [f"{r.profile} · {r.max_depth}/{r.min_leaf}" for r in trials.itertuples()]
    fig, ax = plt.subplots(figsize=(10.6, 6), layout="constrained")
    plot = trials[["macro_f1", "balanced_accuracy"]].mul(100)
    plot.index = names
    plot.rename(columns=METRIC_LABELS).plot.barh(ax=ax, color=["#117D73", "#607894"])
    ax.invert_yaxis()
    ax.set(title="Perbandingan kandidat Random Forest pada validasi per kambing",
           xlabel="Skor (%)", ylabel="Profil fitur · kedalaman/minimum daun", xlim=(0, 100))
    ax.grid(axis="x", alpha=0.22)
    finish(fig, output, "perbandingan_validasi.png")


def metric_chart(summary, output, tag, title):
    # Macro-recall setara dengan balanced accuracy untuk evaluasi ini.
    keys = ["accuracy", "macro_precision", "macro_recall", "macro_f1", "classification_mAP"]
    plot = summary[keys].T.rename(index=METRIC_LABELS).mul(100)
    ax = plot.plot.bar(figsize=(10.4, 4.8), color=MODEL_COLORS, width=0.7)
    for bars in ax.containers:
        ax.bar_label(bars, labels=[f"{bar.get_height():.1f}%" for bar in bars], padding=2, fontsize=9)
    ax.set(title=title, ylabel="Skor (%)", ylim=(0, 109))
    ax.tick_params(axis="x", rotation=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, frameon=False)
    ax.grid(axis="y", alpha=0.22)
    finish(ax.figure, output, f"perbandingan_{tag}.png")


def class_chart(classes, output):
    count = classes.drop_duplicates("kelas").set_index("kelas").jumlah.reindex(LABELS)
    fig, axes = plt.subplots(2, 2, sharey=True, figsize=(13, 7.4), layout="constrained")
    for name, title, ax in zip(["precision", "recall", "f1", "AP"],
                               ["Precision", "Recall", "F1", "Average Precision"], axes.flat):
        table = classes.pivot(index="kelas", columns="model", values=name).reindex(LABELS).mul(100)
        table[["Lama", "Baru"]].plot.bar(ax=ax, color=MODEL_COLORS, width=0.76)
        ax.set(title=title, xlabel="", ylabel="Skor (%)", ylim=(0, 108))
        ax.set_xticks(range(len(LABELS)), [f"{label}\n(n={n})" for label, n in zip(SHORT_LABELS, count)],
                      rotation=0, fontsize=8.5)
        ax.get_legend().remove()
        ax.grid(axis="y", alpha=0.22)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper right", ncol=2)
    fig.suptitle("Metrik per kelas pada uji publik Kamminga 2018", fontsize=15, x=0.07, ha="left")
    finish(fig, output, "metrik_per_kelas_uji_publik.png")


def confusion_chart(matrices, output):
    fig, axes = plt.subplots(1, 2, figsize=(13.4, 5.3), layout="constrained")
    for ax, (name, matrix) in zip(axes, matrices.items()):
        counts = matrix.to_numpy()
        fractions = counts / counts.sum(axis=1, keepdims=True)
        ax.imshow(fractions, vmin=0, vmax=1, cmap="Blues")
        for row, col in np.ndindex(counts.shape):
            ax.text(col, row, f"{counts[row, col]:,}\n{fractions[row, col]:.1%}", ha="center", va="center",
                    fontsize=9, color="white" if fractions[row, col] >= 0.55 else "#1C3145")
        ax.set(title=f"Model {name.lower()}", xlabel="Prediksi", ylabel="Label acuan")
        ax.set_xticks(range(len(LABELS)), SHORT_LABELS, fontsize=8.5)
        ax.set_yticks(range(len(LABELS)), SHORT_LABELS, fontsize=8.5)
    fig.suptitle("Confusion matrix uji publik · persentase per baris", fontsize=15)
    finish(fig, output, "confusion_matrix_uji_publik.png")
