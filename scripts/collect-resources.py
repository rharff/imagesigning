#!/usr/bin/env python3
"""Collect Jenkins, verifier, and node resource metrics from Prometheus."""

from __future__ import annotations

import argparse
import base64
import csv
import json
import math
import os
import re
import shlex
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
RESULTS_DIR = Path(os.environ.get("RESULTS_DIR", ROOT_DIR / "results")).expanduser()
if not RESULTS_DIR.is_absolute():
    RESULTS_DIR = ROOT_DIR / RESULTS_DIR
RESOURCE_FIELDS = [
    "test",
    "condition",
    "level",
    "round_or_iteration",
    "component",
    "cpu_seconds",
    "mem_peak_mib",
    "window_s",
    "warning",
]
IDLE_FIELDS = [
    "condition",
    "start_ms",
    "end_ms",
    "cpu_idle_seconds",
    "cpu_idle_rate",
    "mem_idle_mib",
    "window_s",
    "warning",
]


class CollectionError(RuntimeError):
    """Raised when a required Prometheus or Jenkins request cannot be completed."""


def load_config(path: Path) -> dict[str, str]:
    config: dict[str, str] = {}
    if not path.is_file():
        raise CollectionError(f"Config file not found: {path}")

    for line_number, line in enumerate(path.read_text().splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("export "):
            stripped = stripped[len("export ") :]
        if "=" not in stripped:
            raise CollectionError(f"Invalid config assignment at {path}:{line_number}")
        key, raw_value = stripped.split("=", 1)
        try:
            values = shlex.split(raw_value.strip(), comments=False, posix=True)
        except ValueError as exc:
            raise CollectionError(f"Invalid quoting at {path}:{line_number}: {exc}") from exc
        config[key.strip()] = " ".join(values)

    return config


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def epoch_seconds(milliseconds: str) -> float:
    try:
        return int(milliseconds) / 1000
    except (TypeError, ValueError) as exc:
        raise CollectionError(f"Invalid millisecond timestamp: {milliseconds!r}") from exc


def promql_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def render_query(template: str, *, namespace: str, pods_regex: str, window_s: int, step: str) -> str:
    replacements = {
        "__NAMESPACE__": promql_string(namespace),
        "__PODS_REGEX__": promql_string(pods_regex),
        "__WINDOW__": str(window_s),
        "__STEP__": step,
    }
    query = template
    for placeholder, replacement in replacements.items():
        query = query.replace(placeholder, replacement)
    if re.search(r"__[A-Z0-9_]+__", query):
        raise CollectionError(f"Unresolved placeholder in PromQL template: {query}")
    return query


def url_json(url: str, *, headers: dict[str, str] | None = None) -> dict:
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace").strip()
        try:
            details = json.loads(details).get("error", details)
        except (json.JSONDecodeError, AttributeError):
            pass
        raise CollectionError(
            f"HTTP {exc.code} while requesting {url}: {details[:300]}"
        ) from exc
    except urllib.error.URLError as exc:
        raise CollectionError(f"Request failed for {url}: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise CollectionError(f"Invalid JSON response from {url}") from exc
    return payload


class Prometheus:
    def __init__(self, base_url: str):
        if not base_url:
            raise CollectionError("PROM_URL is required in config.env")
        self.base_url = base_url.rstrip("/")

    def query(self, expression: str, timestamp: float) -> list[dict]:
        params = urllib.parse.urlencode({"query": expression, "time": f"{timestamp:.3f}"})
        payload = url_json(f"{self.base_url}/api/v1/query?{params}")
        if payload.get("status") != "success":
            raise CollectionError(f"Prometheus query failed: {payload.get('error', 'unknown error')}")
        return payload.get("data", {}).get("result", [])

    def query_range(
        self, expression: str, start: float, end: float, step_seconds: int
    ) -> list[dict]:
        params = urllib.parse.urlencode(
            {
                "query": expression,
                "start": f"{start:.3f}",
                "end": f"{end:.3f}",
                "step": f"{step_seconds}s",
            }
        )
        payload = url_json(f"{self.base_url}/api/v1/query_range?{params}")
        if payload.get("status") != "success":
            raise CollectionError(f"Prometheus range query failed: {payload.get('error', 'unknown error')}")
        return payload.get("data", {}).get("result", [])


class Jenkins:
    def __init__(self, base_url: str, username: str, token: str):
        if not base_url or not username or not token:
            raise CollectionError("JENKINS_URL, JENKINS_USER, and JENKINS_TOKEN are required")
        self.base_url = base_url.rstrip("/")
        auth = base64.b64encode(f"{username}:{token}".encode("utf-8")).decode("ascii")
        self.headers = {"Authorization": f"Basic {auth}"}
        self.console_cache: dict[tuple[str, str], str] = {}
        self.timing_cache: dict[tuple[str, str], tuple[str, str]] = {}

    def job_url(self, job: str) -> str:
        job_url = self.base_url
        for segment in job.split("/"):
            job_url += f"/job/{urllib.parse.quote(segment, safe='')}"
        return job_url

    def console_text(self, job: str, build_number: str) -> str:
        cache_key = (job, build_number)
        if cache_key in self.console_cache:
            return self.console_cache[cache_key]
        job_url = self.job_url(job)
        url = f"{job_url}/{urllib.parse.quote(build_number, safe='')}/consoleText"
        request = urllib.request.Request(url, headers=self.headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                text = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            raise CollectionError(f"HTTP {exc.code} while requesting Jenkins console for {job} #{build_number}") from exc
        except urllib.error.URLError as exc:
            raise CollectionError(f"Jenkins console request failed for {job} #{build_number}: {exc.reason}") from exc
        self.console_cache[cache_key] = text
        return text

    def build_timing(self, job: str, build_number: str) -> tuple[str, str]:
        cache_key = (job, build_number)
        if cache_key in self.timing_cache:
            return self.timing_cache[cache_key]
        url = (
            f"{self.job_url(job)}/{urllib.parse.quote(build_number, safe='')}"
            "/api/json?tree=timestamp,duration"
        )
        payload = url_json(url, headers=self.headers)
        try:
            start_ms = int(payload["timestamp"])
            duration_ms = int(payload["duration"])
        except (KeyError, TypeError, ValueError) as exc:
            raise CollectionError(
                f"Jenkins build timing is missing for {job} #{build_number}"
            ) from exc
        if duration_ms <= 0:
            raise CollectionError(
                f"Jenkins build duration is invalid for {job} #{build_number}"
            )
        result = (str(start_ms), str(start_ms + duration_ms))
        self.timing_cache[cache_key] = result
        return result


def console_agent_pod(console_text: str) -> str:
    match = re.search(r"Running on ([^\s]+) in(?:\s|$)", console_text)
    return match.group(1) if match else ""


def condition_value(config: dict[str, str], prefix: str, condition: str) -> str:
    key = f"{prefix}_{condition}"
    value = config.get(key, "").strip()
    if not value:
        raise CollectionError(f"{key} is required in config.env")
    return value


def numeric(value: object) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def query_values(result: list[dict], label: str | None = None) -> dict[str, float]:
    values: dict[str, float] = defaultdict(float)
    for series in result:
        value = numeric(series.get("value", [None, None])[1])
        if value is None:
            continue
        if label is None:
            values["total"] += value
        else:
            label_value = series.get("metric", {}).get(label)
            if label_value:
                values[label_value] += value
    return dict(values)


def counter_deltas(
    start_values: dict[str, float], end_values: dict[str, float]
) -> tuple[dict[str, float], list[str], bool]:
    container_names = set(start_values) | set(end_values)
    warnings: list[str] = []
    missing_at_start = container_names - set(start_values)
    missing_at_end = container_names - set(end_values)
    if missing_at_start:
        warnings.append("CPU series absent at start; zero baseline used")
    if missing_at_end:
        warnings.append("CPU series absent at end: " + ",".join(sorted(missing_at_end)))

    deltas: dict[str, float] = {}
    counter_reset = False
    for name in container_names:
        if name not in end_values:
            continue
        delta = end_values[name] - start_values.get(name, 0.0)
        if delta < 0:
            warnings.append(f"CPU counter reset for container {name}")
            counter_reset = True
        else:
            deltas[name] = delta
    complete = bool(container_names) and not missing_at_end and not counter_reset
    return deltas, warnings, complete


def range_values(result: list[dict]) -> dict[float, float]:
    values: dict[float, float] = defaultdict(float)
    for series in result:
        for timestamp, raw_value in series.get("values", []):
            value = numeric(raw_value)
            if value is not None:
                values[float(timestamp)] += value
    return dict(values)


def average(values: dict[float, float]) -> float | None:
    if not values:
        return None
    return sum(values.values()) / len(values)


def integrate(values: dict[float, float]) -> float | None:
    points = sorted(values.items())
    if len(points) < 2:
        return None
    total = 0.0
    for (time_a, value_a), (time_b, value_b) in zip(points, points[1:]):
        total += (value_a + value_b) * 0.5 * (time_b - time_a)
    return total


def format_number(value: float | None, digits: int = 6) -> str:
    return "" if value is None else f"{value:.{digits}f}"


class ResourceCollector:
    def __init__(self, config: dict[str, str]):
        self.config = config
        self.prometheus = Prometheus(config.get("PROM_URL", ""))
        self.jenkins = Jenkins(
            config.get("JENKINS_URL", ""),
            config.get("JENKINS_USER", ""),
            config.get("JENKINS_TOKEN", ""),
        )
        try:
            self.scrape_interval = int(config.get("SCRAPE_INTERVAL_S", ""))
        except ValueError as exc:
            raise CollectionError("SCRAPE_INTERVAL_S must be a positive integer") from exc
        if self.scrape_interval <= 0:
            raise CollectionError("SCRAPE_INTERVAL_S must be a positive integer")
        self.step = f"{self.scrape_interval}s"
        self.resources_path = RESULTS_DIR / "resources.csv"
        self.idle_path = RESULTS_DIR / "idle.csv"
        existing = read_csv(self.resources_path)
        self.resource_keys = {
            (
                row.get("test", ""),
                row.get("condition", ""),
                row.get("level", ""),
                row.get("round_or_iteration", ""),
                row.get("component", ""),
            )
            for row in existing
        }
        if not self.resources_path.exists():
            write_csv(self.resources_path, RESOURCE_FIELDS, [])

    def _render(
        self, template_key: str, namespace: str, pods_regex: str, window_s: float = 1
    ) -> str:
        template = self.config.get(template_key, "").strip()
        if not template:
            raise CollectionError(f"{template_key} is required in config.env")
        return render_query(
            template,
            namespace=namespace,
            pods_regex=pods_regex,
            window_s=max(1, math.ceil(window_s)),
            step=self.step,
        )

    def _append_resource(
        self,
        test: str,
        condition: str,
        level: str,
        round_or_iteration: str,
        component: str,
        cpu_seconds: float | None,
        mem_peak_mib: float | None,
        window_s: float,
        warnings: list[str],
    ) -> None:
        key = (test, condition, level, round_or_iteration, component)
        if key in self.resource_keys:
            return
        if window_s < 3 * self.scrape_interval:
            warnings.append(
                f"window shorter than 3 scrape intervals ({self.scrape_interval}s)"
            )
        row = {
            "test": test,
            "condition": condition,
            "level": level,
            "round_or_iteration": round_or_iteration,
            "component": component,
            "cpu_seconds": format_number(cpu_seconds),
            "mem_peak_mib": format_number(mem_peak_mib),
            "window_s": format_number(window_s, 3),
            "warning": "; ".join(dict.fromkeys(warnings)),
        }
        with self.resources_path.open("a", newline="", encoding="utf-8") as file:
            csv.DictWriter(file, fieldnames=RESOURCE_FIELDS).writerow(row)
        self.resource_keys.add(key)

    def _cpu_by_container(
        self, namespace: str, pods_regex: str, timestamp: float
    ) -> dict[str, float]:
        expression = self._render(
            "PROM_CONTAINER_CPU_QUERY_TEMPLATE", namespace, pods_regex
        )
        return query_values(self.prometheus.query(expression, timestamp), "container")

    def _container_memory_peaks(
        self, namespace: str, pods_regex: str, timestamp: float, window_s: float
    ) -> dict[str, float]:
        expression = self._render(
            "PROM_CONTAINER_MEMORY_PEAK_QUERY_TEMPLATE",
            namespace,
            pods_regex,
            window_s,
        )
        return query_values(self.prometheus.query(expression, timestamp), "container")

    def _pod_memory_peak(
        self, namespace: str, pods_regex: str, timestamp: float, window_s: float
    ) -> float | None:
        expression = self._render(
            "PROM_POD_MEMORY_PEAK_QUERY_TEMPLATE", namespace, pods_regex, window_s
        )
        values = query_values(self.prometheus.query(expression, timestamp))
        return values.get("total")

    def _collect_agent_window(
        self,
        test: str,
        condition: str,
        level: str,
        iteration: str,
        namespace: str,
        pods: list[str],
        start_ms: str,
        end_ms: str,
        initial_warnings: list[str] | None = None,
        pod_windows: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        start = epoch_seconds(start_ms)
        end = epoch_seconds(end_ms)
        duration = max(0.0, end - start)
        warnings = list(initial_warnings or [])
        if end <= start:
            warnings.append("invalid or zero-length time window")
        pods = sorted(set(pod for pod in pods if pod))
        if not pods:
            warnings.append("Jenkins agent Pod not found in consoleText")
            for component in ("buildah", "imgsign", "pod_total"):
                self._append_resource(
                    test, condition, level, iteration, component,
                    None, None, duration, list(warnings)
                )
            self._append_node(test, condition, level, iteration, start, end, duration)
            return

        pods_regex = "|".join(re.escape(pod) for pod in pods)
        cpu_deltas: dict[str, float] = defaultdict(float)
        cpu_warnings = list(warnings)
        cpu_total_complete = True
        if pod_windows is None:
            cpu_start = self._cpu_by_container(namespace, pods_regex, start)
            cpu_end = self._cpu_by_container(namespace, pods_regex, end)
            deltas, delta_warnings, cpu_total_complete = counter_deltas(
                cpu_start, cpu_end
            )
            cpu_deltas.update(deltas)
            cpu_warnings.extend(delta_warnings)
        else:
            for pod in pods:
                interval = pod_windows.get(pod)
                if interval is None:
                    cpu_total_complete = False
                    cpu_warnings.append(f"missing Jenkins build timing for agent Pod {pod}")
                    continue
                pod_start, pod_end = map(epoch_seconds, interval)
                pod_regex = re.escape(pod)
                pod_cpu_start = self._cpu_by_container(namespace, pod_regex, pod_start)
                pod_cpu_end = self._cpu_by_container(namespace, pod_regex, pod_end)
                deltas, delta_warnings, complete = counter_deltas(
                    pod_cpu_start, pod_cpu_end
                )
                cpu_total_complete = cpu_total_complete and complete
                cpu_warnings.extend(f"{pod}: {warning}" for warning in delta_warnings)
                for container, value in deltas.items():
                    cpu_deltas[container] += value
            cpu_deltas = dict(cpu_deltas)

        memory_peaks = self._container_memory_peaks(
            namespace, pods_regex, end, duration
        )
        total_memory = self._pod_memory_peak(namespace, pods_regex, end, duration)
        for component in ("buildah", "imgsign"):
            component_warnings = list(cpu_warnings)
            if component not in cpu_deltas:
                component_warnings.append(f"no CPU counter for container {component}")
            memory = memory_peaks.get(component)
            if memory is None:
                component_warnings.append(f"no memory series for container {component}")
            self._append_resource(
                test,
                condition,
                level,
                iteration,
                component,
                cpu_deltas.get(component),
                memory / (1024 * 1024) if memory is not None else None,
                duration,
                component_warnings,
            )

        total_warnings = list(cpu_warnings)
        total_cpu: float | None = None
        if cpu_total_complete:
            total_cpu = sum(cpu_deltas.values())
        else:
            total_warnings.append("Pod CPU total incomplete")
        if total_memory is None:
            total_warnings.append("no total Pod memory series")
        self._append_resource(
            test,
            condition,
            level,
            iteration,
            "pod_total",
            total_cpu,
            total_memory / (1024 * 1024) if total_memory is not None else None,
            duration,
            total_warnings,
        )
        self._append_node(test, condition, level, iteration, start, end, duration)

    def _append_node(
        self,
        test: str,
        condition: str,
        level: str,
        iteration: str,
        start: float,
        end: float,
        duration: float,
    ) -> None:
        warnings: list[str] = []
        if end <= start:
            warnings.append("invalid or zero-length time window")
        cpu_query = self.config.get("PROM_NODE_CPU_QUERY_TEMPLATE", "").strip()
        memory_query = self.config.get("PROM_NODE_MEMORY_QUERY_TEMPLATE", "").strip()
        if not cpu_query or not memory_query:
            raise CollectionError("PROM_NODE_CPU_QUERY_TEMPLATE and PROM_NODE_MEMORY_QUERY_TEMPLATE are required")
        cpu_series = self.prometheus.query_range(
            cpu_query, start, end, self.scrape_interval
        )
        memory_series = self.prometheus.query_range(
            memory_query, start, end, self.scrape_interval
        )
        cpu_seconds = integrate(range_values(cpu_series))
        memory_by_time = range_values(memory_series)
        memory_peak = max(memory_by_time.values()) if memory_by_time else None
        if cpu_seconds is None:
            warnings.append("no node CPU samples in window")
        if memory_peak is None:
            warnings.append("no node memory samples in window")
        self._append_resource(
            test,
            condition,
            level,
            iteration,
            "node",
            cpu_seconds,
            memory_peak / (1024 * 1024) if memory_peak is not None else None,
            duration,
            warnings,
        )

    def _idle_rows(self) -> dict[str, dict[str, str]]:
        return {row.get("condition", ""): row for row in read_csv(self.idle_path)}

    def measure_idle(self, conditions: list[str]) -> dict[str, dict[str, str]]:
        rows = self._idle_rows()
        for condition in conditions:
            if condition in rows:
                continue
            namespace = self.config.get("VERIFIER_NAMESPACE", "").strip()
            pods_regex = condition_value(self.config, "VERIFIER_POD_REGEX", condition)
            print(
                f"Measuring {condition} verifier idle baseline for 300 seconds; "
                "keep test workloads stopped."
            )
            start_ms = int(time.time() * 1000)
            time.sleep(300)
            end_ms = int(time.time() * 1000)
            start = start_ms / 1000
            end = end_ms / 1000
            duration = end - start

            cpu_start = self._cpu_by_container(namespace, pods_regex, start)
            cpu_end = self._cpu_by_container(namespace, pods_regex, end)
            idle_deltas, warnings, idle_complete = counter_deltas(cpu_start, cpu_end)
            idle_cpu = sum(idle_deltas.values()) if idle_complete else None
            if not idle_complete:
                warnings.append("verifier CPU counters incomplete during idle window")

            memory_query = self._render(
                "PROM_POD_MEMORY_QUERY_TEMPLATE", namespace, pods_regex
            )
            memory_series = self.prometheus.query_range(
                memory_query, start, end, self.scrape_interval
            )
            memory_average = average(range_values(memory_series))
            if memory_average is None:
                warnings.append("no verifier memory samples during idle window")

            row = {
                "condition": condition,
                "start_ms": str(start_ms),
                "end_ms": str(end_ms),
                "cpu_idle_seconds": format_number(idle_cpu),
                "cpu_idle_rate": format_number(
                    idle_cpu / duration if idle_cpu is not None and duration > 0 else None
                ),
                "mem_idle_mib": format_number(
                    memory_average / (1024 * 1024) if memory_average is not None else None
                ),
                "window_s": format_number(duration, 3),
                "warning": "; ".join(warnings),
            }
            if not self.idle_path.exists():
                write_csv(self.idle_path, IDLE_FIELDS, [])
            with self.idle_path.open("a", newline="", encoding="utf-8") as file:
                csv.DictWriter(file, fieldnames=IDLE_FIELDS).writerow(row)
            rows[condition] = row
        return rows

    def _collect_verifier_window(
        self,
        test: str,
        condition: str,
        level: str,
        round_number: str,
        start_ms: str,
        end_ms: str,
        admission_rows: list[dict[str, str]],
        idle_rows: dict[str, dict[str, str]],
    ) -> None:
        start = epoch_seconds(start_ms)
        end = epoch_seconds(end_ms)
        duration = max(0.0, end - start)
        namespace = self.config.get("VERIFIER_NAMESPACE", "").strip()
        pods_regex = condition_value(self.config, "VERIFIER_POD_REGEX", condition)
        warnings: list[str] = []
        request_count = len(
            [
                row for row in admission_rows
                if row.get("condition") == condition
                and row.get("level") == level
                and row.get("round") == round_number
            ]
        )
        if request_count == 0:
            warnings.append("no matching admission request rows; CPU per request unavailable")
        cpu_start = self._cpu_by_container(namespace, pods_regex, start)
        cpu_end = self._cpu_by_container(namespace, pods_regex, end)
        verifier_deltas, cpu_warnings, cpu_complete = counter_deltas(
            cpu_start, cpu_end
        )
        warnings.extend(cpu_warnings)
        if not cpu_complete:
            raw_cpu = None
            warnings.append("verifier CPU counters incomplete")
        else:
            raw_cpu = sum(verifier_deltas.values())

        idle_row = idle_rows.get(condition, {})
        idle_rate = numeric(idle_row.get("cpu_idle_rate"))
        if idle_rate is None:
            warnings.append("idle CPU rate unavailable")
        net_cpu = None
        if raw_cpu is not None and idle_rate is not None:
            net_cpu = raw_cpu - idle_rate * duration
            if net_cpu < 0:
                warnings.append("idle-adjusted CPU was negative; clamped to zero")
                net_cpu = 0.0
        cpu_per_request = (
            net_cpu / request_count
            if net_cpu is not None and request_count > 0
            else None
        )

        memory_peak = self._pod_memory_peak(namespace, pods_regex, end, duration)
        if memory_peak is None:
            warnings.append("no verifier memory peak series")
        self._append_resource(
            test,
            condition,
            level,
            round_number,
            "verifier_per_request",
            cpu_per_request,
            memory_peak / (1024 * 1024) if memory_peak is not None else None,
            duration,
            warnings,
        )
        self._append_node(test, condition, level, round_number, start, end, duration)

    def _job_for_condition(self, condition: str) -> str:
        return condition_value(self.config, "JENKINS_JOB", condition)

    def _agent_pod_for_build(self, condition: str, build_number: str) -> tuple[str, str]:
        try:
            console = self.jenkins.console_text(
                self._job_for_condition(condition), build_number
            )
        except CollectionError as exc:
            return "", str(exc)
        pod = console_agent_pod(console)
        if not pod:
            return "", f"no 'Running on <pod> in' line in Jenkins build #{build_number}"
        return pod, ""

    def collect_performance(self) -> None:
        path = RESULTS_DIR / "performance.csv"
        rows = read_csv(path)
        if not rows:
            print("No performance rows found; skipping performance windows.")
            return
        fieldnames = list(rows[0].keys())
        if "agent_pod" not in fieldnames:
            fieldnames.append("agent_pod")

        pod_warnings: dict[int, str] = {}
        for index, row in enumerate(rows):
            condition = row.get("condition", "")
            build_number = row.get("build_number", "")
            pod = row.get("agent_pod", "").strip()
            if not pod:
                pod, warning = self._agent_pod_for_build(condition, build_number)
                row["agent_pod"] = pod
                if warning:
                    pod_warnings[index] = warning
        write_csv(path, fieldnames, rows)

        for index, row in enumerate(rows):
            pod = row.get("agent_pod", "").strip()
            condition = row.get("condition", "")
            pod_warning = pod_warnings.get(index, "")
            self._collect_agent_window(
                "performance",
                condition,
                "",
                row.get("iteration", ""),
                self.config.get("JENKINS_NAMESPACE", "").strip(),
                [pod] if pod else [],
                row.get("build_start_ms", ""),
                row.get("build_end_ms", ""),
                [pod_warning] if pod_warning else [],
            )

    def collect_windows(self, idle_rows: dict[str, dict[str, str]]) -> None:
        windows = read_csv(RESULTS_DIR / "windows.csv")
        stages = read_csv(RESULTS_DIR / "stages.csv")
        admission_rows = read_csv(RESULTS_DIR / "admission.csv")
        for window in windows:
            test = window.get("test", "")
            condition = window.get("condition", "")
            level = window.get("level", "")
            round_number = window.get("round", "")
            start_ms = window.get("start_ms", "")
            end_ms = window.get("end_ms", "")

            if test in ("concurrent-pipelines", "pipelines"):
                prefix = f"cp{level}-round{round_number}-build"
                build_numbers = sorted(
                    {
                        row.get("build_number", "")
                        for row in stages
                        if row.get("condition") == condition
                        and row.get("iteration", "").startswith(prefix)
                        and row.get("build_number", "")
                    }
                )
                pods: list[str] = []
                warnings: list[str] = []
                pod_windows: dict[str, tuple[str, str]] = {}
                if level.isdigit() and len(build_numbers) < int(level):
                    warnings.append(
                        f"expected {level} unique Jenkins builds but found "
                        f"{len(build_numbers)}; queue may have coalesced requests"
                    )
                for build_number in build_numbers:
                    pod, warning = self._agent_pod_for_build(condition, build_number)
                    job = self._job_for_condition(condition)
                    if pod:
                        pods.append(pod)
                        try:
                            pod_windows[pod] = self.jenkins.build_timing(
                                job, build_number
                            )
                        except CollectionError as exc:
                            warnings.append(str(exc))
                    if warning:
                        warnings.append(warning)
                if not build_numbers:
                    warnings.append("no matching build numbers in stages.csv")
                self._collect_agent_window(
                    test,
                    condition,
                    level,
                    round_number,
                    self.config.get("JENKINS_NAMESPACE", "").strip(),
                    pods,
                    start_ms,
                    end_ms,
                    warnings,
                    pod_windows,
                )
            elif test in ("admission", "concurrent-admission"):
                if condition not in ("K1", "K2"):
                    continue
                self._collect_verifier_window(
                    test,
                    condition,
                    level,
                    round_number,
                    start_ms,
                    end_ms,
                    admission_rows,
                    idle_rows,
                )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill resource metrics from Prometheus for completed experiments.",
        epilog="Set RESULTS_DIR=... to read and write a separate results directory.",
    )
    parser.add_argument(
        "--idle-only",
        action="store_true",
        help="Measure the missing 5-minute K1/K2 verifier idle baselines, then exit.",
    )
    args = parser.parse_args()

    try:
        config = load_config(SCRIPT_DIR / "config.env")
        collector = ResourceCollector(config)
        if args.idle_only:
            collector.measure_idle(["K1", "K2"])
            return 0

        windows = read_csv(RESULTS_DIR / "windows.csv")
        has_admission_windows = any(
            row.get("test") in ("admission", "concurrent-admission")
            and row.get("condition") in ("K1", "K2")
            for row in windows
        )
        idle_rows = (
            collector.measure_idle(["K1", "K2"])
            if has_admission_windows
            else collector._idle_rows()
        )
        collector.collect_performance()
        collector.collect_windows(idle_rows)
        print(f"Resource rows are in {collector.resources_path}")
    except CollectionError as exc:
        print(f"ERROR: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
