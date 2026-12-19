#!/usr/bin/env python3
"""Summarize experiment CSVs and create metric boxplots."""

import argparse
import math
import os
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import pandas as pd
from scipy.stats import mannwhitneyu


ROOT = Path(__file__).resolve().parent.parent
RESULTS = Path(os.environ.get("RESULTS_DIR", ROOT / "results")).expanduser()
if not RESULTS.is_absolute():
    RESULTS = ROOT / RESULTS
CONDITIONS = ("K0", "K1", "K2")
SIGN_METRICS = (
    "sign_ms_sequential",
    "sign_ms_concurrent_p3",
    "sign_ms_concurrent_p5",
)
PIPELINE_METRICS = (
    "pipeline_ms_sequential",
    "pipeline_round_ms_concurrent_p3",
    "pipeline_round_ms_concurrent_p5",
)
ADMISSION_METRICS = (
    "admission_ms_sequential",
    "admission_ms_concurrent_c1",
    "admission_ms_concurrent_c5",
    "admission_ms_concurrent_c10",
)
METRIC_LABELS = {
    "pipeline_ms_sequential": "pipeline_ms (berurutan)",
    "pipeline_round_ms_concurrent_p3": "durasi putaran pipeline (P=3)",
    "pipeline_round_ms_concurrent_p5": "durasi putaran pipeline (P=5)",
    "sign_ms_sequential": "sign_ms (berurutan)",
    "sign_ms_concurrent_p3": "sign_ms (konkuren P=3)",
    "sign_ms_concurrent_p5": "sign_ms (konkuren P=5)",
    "admission_ms_sequential": "admission_ms (berurutan)",
    "admission_ms_concurrent_c1": "admission_ms (konkuren C=1)",
    "admission_ms_concurrent_c5": "admission_ms (konkuren C=5)",
    "admission_ms_concurrent_c10": "admission_ms (konkuren C=10)",
}
METRICS = (
    *PIPELINE_METRICS,
    *SIGN_METRICS,
    *ADMISSION_METRICS,
    "apply_ms",
)


def read_csv(name: str) -> pd.DataFrame:
    path = RESULTS / name
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def metric_samples(
    metric: str,
    performance: pd.DataFrame,
    stages: pd.DataFrame,
    admission_rounds: pd.DataFrame,
    pipeline_rounds: pd.DataFrame,
    pipeline_failures: pd.DataFrame,
) -> dict[str, pd.Series]:
    samples = {condition: pd.Series(dtype="float64") for condition in CONDITIONS}
    if metric == "pipeline_ms_sequential" and not performance.empty:
        for condition in CONDITIONS:
            samples[condition] = pd.to_numeric(
                performance.loc[
                    performance.condition == condition, "pipeline_ms"
                ],
                errors="coerce",
            ).dropna()
    elif metric in PIPELINE_METRICS[1:] and not pipeline_rounds.empty:
        level = metric.rsplit("_p", maxsplit=1)[1]
        round_rows = pipeline_rounds.loc[
            (pipeline_rounds.test == "concurrent-pipelines")
            & (pipeline_rounds.level.astype(str) == level)
        ].copy()
        for column in ("condition", "level", "round"):
            round_rows[column] = round_rows[column].astype(str)
        round_rows["duration_ms"] = (
            pd.to_numeric(round_rows.end_ms, errors="coerce")
            - pd.to_numeric(round_rows.start_ms, errors="coerce")
        )
        round_rows = round_rows.loc[round_rows.duration_ms > 0]
        if not pipeline_failures.empty:
            failed = pipeline_failures.loc[
                (pipeline_failures.test == "concurrent-pipelines")
                & (pipeline_failures.level.astype(str) == level)
                & (pd.to_numeric(pipeline_failures.failed_builds, errors="coerce") > 0),
                ["condition", "level", "round"],
            ].copy()
            for column in ("condition", "level", "round"):
                failed[column] = failed[column].astype(str)
            round_rows = round_rows.loc[
                ~round_rows.set_index(
                    ["condition", "level", "round"]
                ).index.isin(
                    failed.set_index(["condition", "level", "round"]).index
                )
            ]
        for condition in CONDITIONS:
            samples[condition] = pd.to_numeric(
                round_rows.loc[
                    round_rows.condition == condition, "duration_ms"
                ],
                errors="coerce",
            ).dropna()
    elif metric == "apply_ms" and not performance.empty:
        for condition in CONDITIONS:
            samples[condition] = pd.to_numeric(
                performance.loc[performance.condition == condition, metric],
                errors="coerce",
            ).dropna()
    elif metric in SIGN_METRICS and not stages.empty:
        sign_rows = stages.loc[stages.stage.astype(str).str.casefold() == "sign"]
        iterations = sign_rows["iteration"].fillna("").astype(str)
        if metric == "sign_ms_sequential":
            sign_rows = sign_rows.loc[~iterations.str.startswith("cp")]
        elif metric == "sign_ms_concurrent_p3":
            sign_rows = sign_rows.loc[iterations.str.startswith("cp3-")]
        else:
            sign_rows = sign_rows.loc[iterations.str.startswith("cp5-")]
        for condition in CONDITIONS:
            samples[condition] = pd.to_numeric(
                sign_rows.loc[sign_rows.condition == condition, "duration_ms"],
                errors="coerce",
            ).dropna()
    elif metric in ADMISSION_METRICS:
        if metric == "admission_ms_sequential" and not performance.empty:
            for condition in CONDITIONS:
                samples[condition] = pd.to_numeric(
                    performance.loc[performance.condition == condition, "admission_ms"],
                    errors="coerce",
                ).dropna()
        elif not admission_rounds.empty and "average_duration_ms" in admission_rounds:
            level = metric.rsplit("_c", maxsplit=1)[1]
            for condition in CONDITIONS:
                selected = admission_rounds.loc[
                    (admission_rounds.condition == condition)
                    & (admission_rounds.level.astype(str) == level),
                    "average_duration_ms",
                ]
                samples[condition] = pd.to_numeric(
                    selected,
                    errors="coerce",
                ).dropna()
    return samples


def stats_row(metric: str, condition: str, values: pd.Series,
              baseline_mean: float | None, means: dict[str, float]) -> dict:
    mean = float(values.mean()) if not values.empty else float("nan")
    overhead = float("nan")
    if condition in ("K1", "K2") and baseline_mean not in (None, 0) and pd.notna(mean):
        overhead = (mean - baseline_mean) / baseline_mean * 100
    difference = float("nan")
    if pd.notna(means.get("K1", float("nan"))) and pd.notna(means.get("K2", float("nan"))):
        difference = means["K2"] - means["K1"]
    return {
        "kind": "statistics",
        "metric": metric,
        "condition": condition,
        "n": int(values.count()),
        "mean": mean,
        "std": float(values.std(ddof=1)) if values.count() > 1 else float("nan"),
        "median": float(values.median()) if not values.empty else float("nan"),
        "p95": float(values.quantile(0.95)) if not values.empty else float("nan"),
        "overhead_vs_k0_pct": overhead,
        "k2_minus_k1": difference,
        "ratio_k2_k1": float("nan"),
        "u_statistic": float("nan"),
        "p_value": float("nan"),
        "significant_alpha_0_05": "",
    }


def format_value(value) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def add_figure_legend(fig, note: str | None = None) -> None:
    fig.text(
        0.5,
        0.12,
        "K0 = tanpa signing | K1 = ECDSA P-256 | K2 = ML-DSA-65",
        ha="center",
        fontsize=8,
    )
    fig.text(
        0.5,
        0.09,
        "P = jumlah pipeline Jenkins serentak",
        ha="center",
        fontsize=8,
    )
    fig.text(
        0.5,
        0.06,
        "C = jumlah request admission serentak",
        ha="center",
        fontsize=8,
    )
    fig.text(
        0.5,
        0.03,
        "n = jumlah sampel valid",
        ha="center",
        fontsize=8,
    )
    if note:
        fig.text(0.5, 0.006, note, ha="center", fontsize=7.5)


def set_panel_y_scale(ax, values: list[float]) -> None:
    if not values:
        return
    data_min, data_max = min(values), max(values)
    span = data_max - data_min
    margin = max(span * 0.08, max(abs(data_min), abs(data_max)) * 0.001, 1)
    ax.set_ylim(data_min - margin, data_max + margin)
    ax.yaxis.set_major_locator(
        MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10])
    )
    ax.tick_params(axis="y", labelleft=True, labelsize=8)


def create_pipeline_plot(
    distributions: dict[str, dict[str, pd.Series]],
) -> None:
    titles = {
        "pipeline_ms_sequential": ("Berurutan", "build"),
        "pipeline_round_ms_concurrent_p3": ("Konkuren P=3", "putaran"),
        "pipeline_round_ms_concurrent_p5": ("Konkuren P=5", "putaran"),
    }
    fig, axes = plt.subplots(
        1, len(PIPELINE_METRICS), figsize=(14, 4), squeeze=False
    )
    for ax, metric in zip(axes[0], PIPELINE_METRICS):
        samples = distributions[metric]
        labels = [condition for condition in CONDITIONS if not samples[condition].empty]
        if labels:
            values = [samples[label].div(1000).tolist() for label in labels]
            counts = ", ".join(
                f"{label} n={len(samples[label])}" for label in labels
            )
            ax.boxplot(values, tick_labels=labels)
            ax.set_title(f"{titles[metric][0]}\n{counts} {titles[metric][1]}")
        else:
            ax.text(0.5, 0.5, "Tidak ada data", ha="center", va="center")
            ax.set_xticks([])
            ax.set_title(titles[metric][0])
        panel_values = [
            float(value) / 1000
            for condition in CONDITIONS
            for value in samples[condition]
        ]
        set_panel_y_scale(ax, panel_values)
        ax.set_ylabel("seconds")
        ax.grid(axis="y", alpha=0.25)
    fig.suptitle("Durasi pipeline per mode pengujian")
    add_figure_legend(
        fig,
        "Sumbu Y dalam detik. Panel berurutan menunjukkan durasi satu build; "
        "panel konkuren menunjukkan durasi satu putaran penuh. Putaran gagal "
        "tidak dihitung.",
    )
    fig.tight_layout(rect=(0, 0.19, 1, 0.9))
    fig.savefig(RESULTS / "pipeline_ms.png", dpi=150)
    plt.close(fig)


def create_sign_plot(distributions: dict[str, dict[str, pd.Series]]) -> None:
    titles = {
        "sign_ms_sequential": "Berurutan",
        "sign_ms_concurrent_p3": "Konkuren P=3",
        "sign_ms_concurrent_p5": "Konkuren P=5",
    }
    fig, axes = plt.subplots(
        1, len(SIGN_METRICS), figsize=(14, 4), squeeze=False
    )
    for ax, metric in zip(axes[0], SIGN_METRICS):
        samples = distributions[metric]
        labels = [condition for condition in ("K1", "K2") if not samples[condition].empty]
        if labels:
            values = [samples[label].tolist() for label in labels]
            counts = ", ".join(
                f"{label} n={len(samples[label])}" for label in labels
            )
            ax.boxplot(values, tick_labels=labels)
            ax.set_title(f"{titles[metric]}\n{counts}")
        else:
            ax.text(0.5, 0.5, "Tidak ada data", ha="center", va="center")
            ax.set_xticks([])
            ax.set_title(titles[metric])
        panel_values = [
            float(value)
            for condition in ("K1", "K2")
            for value in samples[condition]
        ]
        set_panel_y_scale(ax, panel_values)
        ax.set_ylabel("milliseconds")
        ax.grid(axis="y", alpha=0.25)
    fig.suptitle("sign_ms per mode pengujian")
    add_figure_legend(
        fig,
        "Rentang sumbu-Y berbeda tiap panel; perhatikan angka skala. "
        "Outlier bukan otomatis data salah.",
    )
    fig.tight_layout(rect=(0, 0.19, 1, 0.9))
    fig.savefig(RESULTS / "sign_ms.png", dpi=150)
    plt.close(fig)


def create_admission_plot(distributions: dict[str, dict[str, pd.Series]]) -> None:
    titles = {
        "admission_ms_sequential": "Berurutan",
        "admission_ms_concurrent_c1": "Konkuren C=1",
        "admission_ms_concurrent_c5": "Konkuren C=5",
        "admission_ms_concurrent_c10": "Konkuren C=10",
    }
    fig, axes = plt.subplots(
        1, len(ADMISSION_METRICS), figsize=(17, 4), squeeze=False
    )
    for ax, metric in zip(axes[0], ADMISSION_METRICS):
        samples = distributions[metric]
        labels = [condition for condition in ("K1", "K2") if not samples[condition].empty]
        if labels:
            values = [samples[label].tolist() for label in labels]
            counts = ", ".join(
                f"{label} n={len(samples[label])}" for label in labels
            )
            ax.boxplot(values, tick_labels=labels)
            ax.set_title(f"{titles[metric]}\n{counts}")
        else:
            ax.text(0.5, 0.5, "Tidak ada data", ha="center", va="center")
            ax.set_xticks([])
            ax.set_title(titles[metric])
        panel_values = [
            float(value)
            for condition in ("K1", "K2")
            for value in samples[condition]
        ]
        set_panel_y_scale(ax, panel_values)
        ax.set_ylabel("milliseconds")
        ax.grid(axis="y", alpha=0.25)
    fig.suptitle("admission_ms per mode pengujian")
    add_figure_legend(
        fig,
        "Rentang sumbu-Y berbeda tiap panel; perhatikan angka skala.",
    )
    fig.tight_layout(rect=(0, 0.19, 1, 0.9))
    fig.savefig(RESULTS / "admission_ms.png", dpi=150)
    plt.close(fig)


def resource_plot(
    resources: pd.DataFrame,
    test: str,
    components: tuple[str, ...],
    categories: list[tuple[str, str, str]],
    output_name: str,
    title: str,
) -> None:
    if resources.empty:
        return

    def normalized_level(value) -> str:
        if pd.isna(value) or not str(value).strip():
            return ""
        try:
            number = float(value)
        except ValueError:
            return str(value)
        return str(int(number)) if number.is_integer() else str(number)

    cpu_ylabel = (
        "CPU per request (seconds)"
        if test == "concurrent-admission"
        else "CPU used (seconds)"
    )
    metrics = (
        ("cpu_seconds", cpu_ylabel),
        ("mem_peak_mib", "Peak memory (MiB)"),
    )
    fig, axes = plt.subplots(
        len(metrics),
        len(components),
        figsize=(5 * len(components), 8),
        squeeze=False,
    )
    colors = {"K0": "#6b7280", "K1": "#2563eb", "K2": "#d97706"}

    for row_index, (metric, ylabel) in enumerate(metrics):
        for column_index, component in enumerate(components):
            ax = axes[row_index][column_index]
            component_rows = resources.loc[
                (resources["test"] == test)
                & (resources["component"] == component)
            ]
            means: list[float] = []
            deviations: list[float] = []
            labels: list[str] = []
            available: list[bool] = []
            category_colors: list[str] = []

            for condition, level, category_label in categories:
                selected = component_rows.loc[
                    (component_rows["condition"] == condition)
                    & (component_rows["level"].map(normalized_level) == level)
                ]
                values = pd.to_numeric(selected[metric], errors="coerce").dropna()
                has_values = not values.empty
                available.append(has_values)
                means.append(float(values.mean()) if has_values else 0.0)
                deviations.append(
                    float(values.std(ddof=1))
                    if len(values) > 1
                    else 0.0
                )
                sample_label = f"{category_label}\nn={len(values)}"
                if not has_values:
                    sample_label += "\nno data"
                labels.append(sample_label)
                category_colors.append(colors.get(condition, "#6b7280"))

            positions = list(range(len(categories)))
            for index, has_values in enumerate(available):
                if has_values:
                    ax.bar(
                        positions[index],
                        means[index],
                        yerr=deviations[index],
                        capsize=3,
                        color=category_colors[index],
                        width=0.72,
                    )

            ax.set_xticks(positions, labels, rotation=35, ha="right")
            ax.set_ylabel(ylabel)
            ax.set_title(component)
            ax.grid(axis="y", alpha=0.25)
            ax.set_axisbelow(True)

    handles = [
        plt.Rectangle((0, 0), 1, 1, color=colors[condition], label=condition)
        for condition in ("K0", "K1", "K2")
        if any(category[0] == condition for category in categories)
    ]
    fig.suptitle(title, y=0.995)
    fig.legend(
        handles=handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.965),
        ncol=len(handles),
    )
    add_figure_legend(fig)
    fig.tight_layout(rect=(0, 0.18, 1, 0.9))
    fig.savefig(RESULTS / output_name, dpi=150)
    plt.close(fig)


def create_resource_plots(resources: pd.DataFrame) -> list[str]:
    if resources.empty:
        return []

    created: list[str] = []
    performance_categories = [
        (condition, "", condition) for condition in CONDITIONS
    ]
    pipeline_categories = [
        (condition, str(level), f"{condition} P={level}")
        for condition in CONDITIONS
        for level in (3, 5)
    ]
    admission_categories = [
        (condition, str(level), f"{condition} C={level}")
        for condition in ("K1", "K2")
        for level in (1, 5, 10)
    ]
    plots = (
        (
            "performance",
            ("buildah", "imgsign", "pod_total"),
            performance_categories,
            "resource-performance.png",
            "Resource usage: sequential performance runs",
        ),
        (
            "concurrent-pipelines",
            ("buildah", "imgsign", "pod_total"),
            pipeline_categories,
            "resource-concurrent-pipelines.png",
            "Resource usage: concurrent Jenkins pipelines",
        ),
        (
            "concurrent-admission",
            ("verifier_per_request",),
            admission_categories,
            "resource-concurrent-admission.png",
            "Verifier resource usage: concurrent admission",
        ),
    )
    for test, components, categories, filename, title in plots:
        if (resources["test"] == test).any():
            resource_plot(
                resources,
                test,
                components,
                categories,
                filename,
                title,
            )
            created.append(filename)
    return created


def normalized_resource_level(value) -> str:
    if pd.isna(value) or not str(value).strip():
        return ""
    try:
        number = float(value)
    except ValueError:
        return str(value)
    return str(int(number)) if number.is_integer() else str(number)


def resource_values(
    resources: pd.DataFrame,
    test: str,
    condition: str,
    level: str,
    component: str,
    metric: str,
) -> pd.Series:
    selected = resources.loc[
        (resources["test"] == test)
        & (resources["condition"] == condition)
        & (resources["level"].map(normalized_resource_level) == level)
        & (resources["component"] == component),
        metric,
    ]
    return pd.to_numeric(selected, errors="coerce").dropna()


def mean_sd_text(values: pd.Series, digits: int = 2) -> str:
    if values.empty:
        return f"— (n={len(values)})"
    deviation = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    return (
        f"{values.mean():.{digits}f} ± {deviation:.{digits}f} "
        f"(n={len(values)})"
    )


def resource_component_text(
    resources: pd.DataFrame,
    test: str,
    condition: str,
    level: str,
    component: str,
) -> str:
    cpu = resource_values(
        resources, test, condition, level, component, "cpu_seconds"
    )
    memory = resource_values(
        resources, test, condition, level, component, "mem_peak_mib"
    )
    cpu_text = mean_sd_text(cpu, 5 if test == "concurrent-admission" else 2)
    memory_text = mean_sd_text(memory, 2)
    return f"{cpu_text} / {memory_text}"


def configured_scrape_interval() -> int | None:
    for path in (ROOT / "scripts/config.env", ROOT / "scripts/config.env.example"):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"\s*SCRAPE_INTERVAL_S\s*=\s*[\"']?(\d+)", line)
            if match:
                return int(match.group(1))
    return None


def resource_summary_markdown(resources: pd.DataFrame) -> list[str]:
    if resources.empty:
        return ["## Resource (CPU dan memori)", "", "Data `resources.csv` tidak tersedia.", ""]

    lines = [
        "## Resource (CPU dan memori)",
        "",
        "Nilai ditulis sebagai mean ± simpangan baku sampel. CPU adalah waktu CPU "
        "akumulatif dalam detik; memori adalah puncak MiB selama window. `n` "
        "menunjukkan jumlah window dengan data untuk metrik tersebut.",
        "",
        "### Performa Jenkins berurutan",
        "",
        "Setiap kondisi memiliki 20 window. `pod_total` mencakup seluruh container "
        "di Pod agent; `node` adalah penggunaan seluruh node K3s selama window.",
        "",
        "| Kondisi | Buildah CPU / peak MiB | imgsign CPU / peak MiB | Total Pod agent CPU / peak MiB | Node CPU / peak MiB |",
        "|---|---|---|---|---|",
    ]
    for condition in CONDITIONS:
        cells = [
            resource_component_text(
                resources, "performance", condition, "", component
            )
            for component in ("buildah", "imgsign", "pod_total", "node")
        ]
        lines.append(f"| {condition} | " + " | ".join(cells) + " |")

    lines.extend([
        "",
        "### Pipeline Jenkins konkuren",
        "",
        "`P` adalah jumlah pipeline yang dijalankan bersamaan; tiap kondisi dan P "
        "terdiri dari lima putaran. Nilai container dan total Pod agent "
        "merupakan agregat seluruh Pod agent dalam satu putaran, bukan rata-rata "
        "per Pod.",
        "",
        "| P | Kondisi | Buildah CPU / peak MiB | imgsign CPU / peak MiB | Total Pod agent CPU / peak MiB | Node CPU / peak MiB |",
        "|---:|---|---|---|---|---|",
    ])
    for level in ("3", "5"):
        for condition in CONDITIONS:
            cells = [
                resource_component_text(
                    resources, "concurrent-pipelines", condition, level, component
                )
                for component in ("buildah", "imgsign", "pod_total", "node")
            ]
            lines.append(
                f"| {level} | {condition} | " + " | ".join(cells) + " |"
            )

    lines.extend([
        "",
        "### Concurrent admission",
        "",
        "`C` adalah jumlah request admission bersamaan. Verifier CPU sudah "
        "dikurangi baseline idle dan dibagi jumlah request "
        "yang tercatat; memori adalah puncak selama window putaran. Nilai node "
        "mencakup seluruh node, bukan hanya verifier.",
        "",
        "| Kondisi | C | Verifier CPU per request (s) | Verifier peak MiB | Node CPU (s) | Node peak MiB |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for condition in ("K1", "K2"):
        for level in ("1", "5", "10"):
            verifier_cpu = resource_values(
                resources, "concurrent-admission", condition, level,
                "verifier_per_request", "cpu_seconds",
            )
            verifier_memory = resource_values(
                resources, "concurrent-admission", condition, level,
                "verifier_per_request", "mem_peak_mib",
            )
            node_cpu = resource_values(
                resources, "concurrent-admission", condition, level,
                "node", "cpu_seconds",
            )
            node_memory = resource_values(
                resources, "concurrent-admission", condition, level,
                "node", "mem_peak_mib",
            )
            lines.append(
                f"| {condition} | {level} | {mean_sd_text(verifier_cpu, 5)} | "
                f"{mean_sd_text(verifier_memory)} | {mean_sd_text(node_cpu)} | "
                f"{mean_sd_text(node_memory)} |"
            )

    warning_text = resources["warning"].fillna("").astype(str)
    warning_rows = int(warning_text.str.strip().ne("").sum())
    short_rows = int(
        warning_text.str.contains("window shorter than 3 scrape intervals", regex=False).sum()
    )
    missing_node_cpu = int(
        warning_text.str.contains("no node CPU samples in window", regex=False).sum()
    )
    scrape_interval = configured_scrape_interval()
    if scrape_interval is None:
        scrape_note = "Nilai `SCRAPE_INTERVAL_S` tidak ditemukan di config."
    else:
        scrape_note = (
            f"Konfigurasi collector memakai `SCRAPE_INTERVAL_S={scrape_interval}` s; "
            f"ambang tiga interval adalah {3 * scrape_interval} s."
        )
    lines.extend([
        "",
        "### Catatan interpretasi",
        "",
        f"- {warning_rows} dari {len(resources)} baris memiliki setidaknya satu warning. "
        f"{scrape_note} Ada {short_rows} baris resource dengan window di bawah ambang "
        f"dan {missing_node_cpu} baris tanpa sampel CPU node.",
        "- Counter CPU yang belum ada di awal window membuat collector memakai "
        "baseline nol; nilai CPU terkait dapat terhitung lebih rendah. Karena itu "
        "warning bukan alasan untuk membuang seluruh baris—periksa per metrik dan "
        "komponennya. Baris `imgsign` K0 tanpa data memang diharapkan karena K0 "
        "tidak menjalankan container signer.",
        "- Agregat concurrent pipeline adalah total konsumsi per putaran. Untuk "
        "mendapatkan puncak memori rata-rata per Pod secara tepat, perlu query "
        "Prometheus yang mempertahankan label Pod; membagi puncak agregat dengan P "
        "hanya menghasilkan pendekatan.",
        "- CPU dalam detik adalah konsumsi akumulatif selama window, bukan "
        "persentase penggunaan CPU. Durasi window dapat berbeda, jadi bandingkan "
        "nilai node dan total antar-kondisi dengan memperhatikan durasi serta "
        "jumlah pipeline/request yang diselesaikan.",
        "- Tabel menampilkan window mentah. K0/P=5 mencakup putaran 5 yang memiliki "
        "build gagal; anomali dan estimasi terpisah dicatat di `anomalies.csv`.",
        "",
        "### Grafik resource",
        "",
        "- [Performa berurutan](resource-performance.png)",
        "- [Pipeline konkuren](resource-concurrent-pipelines.png)",
        "- [Admission konkuren](resource-concurrent-admission.png)",
        "",
    ])
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description="Analisis hasil eksperimen imgsign.")
    parser.parse_args()

    required = ("performance.csv", "stages.csv", "size.csv")
    missing = [name for name in required if not (RESULTS / name).exists()]
    if missing:
        raise SystemExit(
            "CSV hasil belum lengkap di results/: " + ", ".join(missing)
            + ". Jalankan skrip eksperimen terlebih dahulu."
        )

    performance = read_csv("performance.csv")
    stages = read_csv("stages.csv")
    sizes = read_csv("size.csv")
    pipeline_rounds = read_csv("windows.csv")
    pipeline_failures = read_csv("pipeline-failures.csv")
    admission_rounds = read_csv("admission-rounds.csv")
    resources = read_csv("resources.csv")

    rows: list[dict] = []
    distributions: dict[str, dict[str, pd.Series]] = {}
    for metric in METRICS:
        samples = metric_samples(
            metric,
            performance,
            stages,
            admission_rounds,
            pipeline_rounds,
            pipeline_failures,
        )
        distributions[metric] = samples
        means = {
            condition: float(values.mean()) if not values.empty else float("nan")
            for condition, values in samples.items()
        }
        baseline = means["K0"]
        for condition in CONDITIONS:
            rows.append(stats_row(metric, condition, samples[condition], baseline, means))
        for left, right in (("K0", "K1"), ("K0", "K2"), ("K1", "K2")):
            a, b = samples[left], samples[right]
            if a.empty or b.empty:
                statistic = p_value = float("nan")
                significant = ""
            else:
                test = mannwhitneyu(a, b, alternative="two-sided")
                statistic, p_value = float(test.statistic), float(test.pvalue)
                significant = "yes" if p_value < 0.05 else "no"
            rows.append({
                "kind": "mann_whitney",
                "metric": metric,
                "condition": f"{left}_vs_{right}",
                "n": int(len(a) + len(b)),
                "mean": float("nan"),
                "std": float("nan"),
                "median": float("nan"),
                "p95": float("nan"),
                "overhead_vs_k0_pct": float("nan"),
                "k2_minus_k1": float("nan"),
                "ratio_k2_k1": float("nan"),
                "u_statistic": statistic,
                "p_value": p_value,
                "significant_alpha_0_05": significant,
            })

    size_ratio = float("nan")
    if not sizes.empty and "total_artifact_bytes" in sizes:
        size_means = {
            condition: pd.to_numeric(
                sizes.loc[sizes.condition == condition, "total_artifact_bytes"],
                errors="coerce",
            ).dropna().mean()
            for condition in ("K1", "K2")
        }
        if pd.notna(size_means["K1"]) and size_means["K1"] != 0 and pd.notna(size_means["K2"]):
            size_ratio = float(size_means["K2"] / size_means["K1"])
    rows.append({
        "kind": "size_ratio",
        "metric": "total_artifact_bytes",
        "condition": "K2_over_K1",
        "n": int(len(sizes)) if not sizes.empty else 0,
        "mean": float("nan"),
        "std": float("nan"),
        "median": float("nan"),
        "p95": float("nan"),
        "overhead_vs_k0_pct": float("nan"),
        "k2_minus_k1": float("nan"),
        "ratio_k2_k1": size_ratio,
        "u_statistic": float("nan"),
        "p_value": float("nan"),
        "significant_alpha_0_05": "",
    })

    summary = pd.DataFrame(rows)
    summary_path = RESULTS / "summary.csv"
    summary.to_csv(summary_path, index=False, na_rep="")

    md: list[str] = [
        "# Ringkasan eksperimen imgsign",
        "",
        "Simpangan baku memakai sample standard deviation (ddof=1); p95 memakai quantile 0.95.",
        "Overhead dihitung sebagai `(mean_K - mean_K0) / mean_K0 * 100%`; selisih K1 vs K2 adalah `mean_K2 - mean_K1`.",
        "",
        "## Statistik metrik",
        "",
        "| Metrik | Kondisi | n | Rata-rata | SD | Median | p95 | Overhead vs K0 (%) | K2 - K1 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        if row["kind"] == "statistics":
            md.append(
                "| {metric} | {condition} | {n} | {mean} | {std} | {median} | {p95} | {overhead_vs_k0_pct} | {k2_minus_k1} |".format(
                    **{
                        **{key: format_value(value) for key, value in row.items()},
                        "metric": METRIC_LABELS.get(row["metric"], row["metric"]),
                    }
                )
            )
    md.extend([
        "",
        "## Uji Mann-Whitney U",
        "",
        "Uji dua sisi dengan alpha 0.05. Baris dengan p-value kosong tidak memiliki sampel pada salah satu kelompok.",
        "",
        "| Metrik | Perbandingan | U | p-value | Signifikan |",
        "|---|---|---:|---:|---|",
    ])
    for row in rows:
        if row["kind"] == "mann_whitney":
            md.append(
                f"| {METRIC_LABELS.get(row['metric'], row['metric'])} | {row['condition']} | "
                f"{format_value(row['u_statistic'])} | "
                f"{format_value(row['p_value'])} | {row['significant_alpha_0_05']} |"
            )
    md.extend([
        "",
        "## Ukuran artefak",
        "",
        f"Rasio rata-rata total artifact bytes K2/K1: {format_value(size_ratio)}.",
        "",
        "## Boxplot",
        "",
        "Semua grafik menyertakan legenda untuk K0/K1/K2, P, C, dan n. Grafik "
        "pipeline_ms memisahkan build berurutan dan putaran konkuren P=3/P=5. "
        "Durasi putaran konkuren adalah waktu keseluruhan dari mulai sampai "
        "seluruh build pada putaran selesai, bukan latensi satu build; putaran "
        "dengan build gagal tidak dihitung. Nilai n pada panel konkuren adalah "
        "jumlah putaran valid. Grafik pipeline ditampilkan dalam detik, "
        "sementara statistik ringkasan menggunakan milidetik. Grafik sign_ms "
        "memisahkan pengujian berurutan, "
        "konkuren P=3, dan konkuren P=5; "
        "admission_ms memisahkan pengujian berurutan dan konkuren C=1, C=5, serta "
        "C=10. Setiap panel memakai rentang sumbu-Y tersendiri, jadi perhatikan "
        "angka skala saat membandingkan panel. Sampel admission konkuren adalah "
        "rata-rata per putaran (n=3 per kondisi dan level C), sedangkan sampel "
        "berurutan berasal dari run individual. "
        "Pada P=3/P=5, build dalam putaran yang sama berjalan bersamaan sehingga "
        "uji Mann–Whitney berbasis build bersifat eksploratif karena sampel dapat "
        "berkorelasi.",
        "",
    ])
    (RESULTS / "summary.md").write_text("\n".join(md), encoding="utf-8")

    create_pipeline_plot(distributions)
    create_sign_plot(distributions)
    create_admission_plot(distributions)
    create_resource_plots(resources)
    with (RESULTS / "summary.md").open("a", encoding="utf-8") as file:
        file.write("\n" + "\n".join(resource_summary_markdown(resources)))

    print(f"Ringkasan tersimpan: {summary_path} dan {RESULTS / 'summary.md'}")


if __name__ == "__main__":
    main()
