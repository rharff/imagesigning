#!/usr/bin/env python3
"""Summarize experiment CSVs and create metric boxplots."""

import argparse
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from scipy.stats import mannwhitneyu


ROOT = Path(__file__).resolve().parent.parent
RESULTS = Path(os.environ.get("RESULTS_DIR", ROOT / "results")).expanduser()
if not RESULTS.is_absolute():
    RESULTS = ROOT / RESULTS
CONDITIONS = ("K0", "K1", "K2")
METRICS = ("pipeline_ms", "sign_ms", "admission_ms", "apply_ms")


def read_csv(name: str) -> pd.DataFrame:
    path = RESULTS / name
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def metric_samples(metric: str, performance: pd.DataFrame, stages: pd.DataFrame,
                   admission_rounds: pd.DataFrame) -> dict[str, pd.Series]:
    samples = {condition: pd.Series(dtype="float64") for condition in CONDITIONS}
    if metric == "pipeline_ms" and not performance.empty:
        for condition in CONDITIONS:
            samples[condition] = pd.to_numeric(
                performance.loc[performance.condition == condition, metric],
                errors="coerce",
            ).dropna()
    elif metric == "apply_ms" and not performance.empty:
        for condition in CONDITIONS:
            samples[condition] = pd.to_numeric(
                performance.loc[performance.condition == condition, metric],
                errors="coerce",
            ).dropna()
    elif metric == "sign_ms" and not stages.empty:
        sign_rows = stages.loc[stages.stage.astype(str).str.casefold() == "sign"]
        for condition in CONDITIONS:
            samples[condition] = pd.to_numeric(
                sign_rows.loc[sign_rows.condition == condition, "duration_ms"],
                errors="coerce",
            ).dropna()
    elif metric == "admission_ms":
        collected: dict[str, list[float]] = {condition: [] for condition in CONDITIONS}
        if not performance.empty and "admission_ms" in performance:
            for condition in CONDITIONS:
                values = pd.to_numeric(
                    performance.loc[performance.condition == condition, "admission_ms"],
                    errors="coerce",
                ).dropna()
                collected[condition].extend(values.tolist())
        if not admission_rounds.empty and "average_duration_ms" in admission_rounds:
            for condition in CONDITIONS:
                values = pd.to_numeric(
                    admission_rounds.loc[
                        admission_rounds.condition == condition, "average_duration_ms"
                    ],
                    errors="coerce",
                ).dropna()
                collected[condition].extend(values.tolist())
        samples = {
            condition: pd.Series(collected[condition], dtype="float64")
            for condition in CONDITIONS
        }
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
    fig.tight_layout(rect=(0, 0, 1, 0.9))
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
    admission_rounds = read_csv("admission-rounds.csv")
    resources = read_csv("resources.csv")

    rows: list[dict] = []
    distributions: dict[str, dict[str, pd.Series]] = {}
    for metric in METRICS:
        samples = metric_samples(metric, performance, stages, admission_rounds)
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
                    **{key: format_value(value) for key, value in row.items()}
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
                f"| {row['metric']} | {row['condition']} | {format_value(row['u_statistic'])} | "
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
        "Dibuat untuk pipeline_ms, sign_ms, dan admission_ms sebagai file PNG di direktori hasil yang dipilih.",
        "",
    ])
    (RESULTS / "summary.md").write_text("\n".join(md), encoding="utf-8")

    for metric in ("pipeline_ms", "sign_ms", "admission_ms"):
        samples = distributions[metric]
        labels = [condition for condition in CONDITIONS if not samples[condition].empty]
        fig, ax = plt.subplots(figsize=(7, 4))
        if labels:
            ax.boxplot([samples[label].tolist() for label in labels], tick_labels=labels)
        else:
            ax.text(0.5, 0.5, "Tidak ada data", ha="center", va="center")
            ax.set_xticks([])
        ax.set_title(metric)
        ax.set_ylabel("milliseconds")
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()
        fig.savefig(RESULTS / f"{metric}.png", dpi=150)
        plt.close(fig)

    resource_plots = create_resource_plots(resources)
    if resource_plots:
        warning_count = (
            int(resources["warning"].fillna("").astype(bool).sum())
            if "warning" in resources
            else 0
        )
        with (RESULTS / "summary.md").open("a", encoding="utf-8") as file:
            file.write(
                "\n## Resource comparison\n\n"
                "Bars show the mean across recorded windows; error bars show "
                "sample standard deviation. CPU is accumulated CPU time "
                "(verifier CPU is idle-adjusted and divided by request count); "
                "memory is peak MiB. Missing measurements are labeled `no data`, "
                "not treated as zero. Check `resources.csv` warning column "
                f"before interpreting the charts ({warning_count} rows have warnings).\n\n"
            )
            for filename in resource_plots:
                file.write(f"- [{filename}]({filename})\n")
            file.write("")

    print(f"Ringkasan tersimpan: {summary_path} dan {RESULTS / 'summary.md'}")


if __name__ == "__main__":
    main()
