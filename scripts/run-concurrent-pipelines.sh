#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == "--help" ]]; then
  cat <<'HELP'
Usage: scripts/run-concurrent-pipelines.sh

Untuk tiap PIPELINE_LEVELS dan kondisi K0/K1/K2, memicu sejumlah build
Jenkins serentak selama PIPELINE_ROUNDS putaran. Hasil ditambahkan ke
results/stages.csv, results/windows.csv, dan results/pipeline-failures.csv.
Urutan kondisi dan level diseimbangkan antar-putaran.
HELP
  exit 0
fi
[[ $# == 0 ]] || { printf 'Argumen tidak dikenal: %s\n' "$*" >&2; exit 2; }
# shellcheck source=common.sh
source "$SCRIPT_DIR/common.sh"

need curl
need jq
need_config JENKINS_URL JENKINS_USER JENKINS_TOKEN \
  JENKINS_JOB_K0 JENKINS_JOB_K1 JENKINS_JOB_K2
[[ "$PIPELINE_ROUNDS" =~ ^[1-9][0-9]*$ ]] || die "PIPELINE_ROUNDS harus integer positif"

stages_file="$RESULTS_DIR/stages.csv"
windows_file="$RESULTS_DIR/windows.csv"
failures_file="$RESULTS_DIR/pipeline-failures.csv"
csv_init "$stages_file" 'iteration,condition,build_number,stage,duration_ms'
csv_init "$windows_file" 'test,condition,level,round,start_ms,end_ms'
csv_init "$failures_file" 'test,condition,level,round,failed_builds,total_builds'
jenkins_ready

condition_job() {
  case "$1" in
    K0) printf '%s' "$JENKINS_JOB_K0" ;;
    K1) printf '%s' "$JENKINS_JOB_K1" ;;
    K2) printf '%s' "$JENKINS_JOB_K2" ;;
  esac
}

read -r -a levels <<< "$PIPELINE_LEVELS"
conditions=(K0 K1 K2)
[[ ${#levels[@]} -gt 0 ]] || die "PIPELINE_LEVELS tidak boleh kosong"
for level in "${levels[@]}"; do
  [[ "$level" =~ ^[1-9][0-9]*$ ]] || die "PIPELINE_LEVELS memuat nilai tidak valid: $level"
done
for condition in "${conditions[@]}"; do
  job_url="$(jenkins_job_url "$(condition_job "$condition")")"
  job_json="$(curl -fsS -u "$JENKINS_USER:$JENKINS_TOKEN" \
    "${job_url}/api/json?tree=concurrentBuild")" ||
    die "Gagal memeriksa konfigurasi Jenkins job $condition"
  if [[ "$(jq -r '.concurrentBuild // false' <<<"$job_json")" != true ]]; then
    die "Jenkins job $condition tidak mengizinkan build paralel"
  fi
done

for ((round = 1; round <= PIPELINE_ROUNDS; round++)); do
  level_offset=$(((round - 1) % ${#levels[@]}))
  for ((level_index = 0; level_index < ${#levels[@]}; level_index++)); do
    level="${levels[$(((level_index + level_offset) % ${#levels[@]}))]}"
    condition_offset=$(((round - 1 + level_index) % ${#conditions[@]}))
    for ((condition_index = 0; condition_index < ${#conditions[@]}; condition_index++)); do
      condition="${conditions[$(((condition_index + condition_offset) % ${#conditions[@]}))]}"
      job_url="$(jenkins_job_url "$(condition_job "$condition")")"
      window_pattern="\"concurrent-pipelines\",\"$condition\",\"$level\",\"$round\","
      if csv_has "$windows_file" "$window_pattern"; then
        continue
      fi

      start_ms="$(now_ms)"
      build_numbers=()
      build_urls=()
      for ((build_index = 1; build_index <= level; build_index++)); do
        queue_url="$(jenkins_trigger "$job_url")"
        # Wait until this item is scheduled so Jenkins cannot merge identical queued triggers.
        jenkins_wait_build_start "$queue_url"
        build_numbers+=("$JENKINS_STARTED_BUILD_NUMBER")
        build_urls+=("$JENKINS_STARTED_BUILD_URL")
      done

      failed=0
      for ((build_index = 1; build_index <= level; build_index++)); do
        jenkins_wait_build_details \
          "${build_numbers[$((build_index - 1))]}" \
          "${build_urls[$((build_index - 1))]}"
        build_number="$JENKINS_BUILD_NUMBER"
        build_json="$JENKINS_BUILD_JSON"
        build_url="$JENKINS_BUILD_URL"
        result="$(jq -r '.result // "UNKNOWN"' <<<"$build_json")"
        if [[ "$result" != SUCCESS ]]; then
          ((failed += 1))
          printf 'Build gagal: %s level=%s round=%s #%s (%s)\n' \
            "$condition" "$level" "$round" "$build_number" "$result" >&2
        fi

        if stages_json="$(jenkins_stages_json "$build_url")"; then
          stage_iteration="cp${level}-round${round}-build${build_index}"
          append_stage_rows "$stages_file" "$stage_iteration" "$condition" \
            "$build_number" "$stages_json"
        else
          printf 'PERINGATAN: wfapi/describe tidak tersedia untuk build #%s\n' "$build_number" >&2
        fi
      done
      end_ms="$(now_ms)"
      csv_append "$windows_file" 'concurrent-pipelines' "$condition" "$level" \
        "$round" "$start_ms" "$end_ms"
      csv_append "$failures_file" 'concurrent-pipelines' "$condition" "$level" \
        "$round" "$failed" "$level"
      printf 'Pipeline %s P=%s putaran %s selesai; gagal=%s\n' \
        "$condition" "$level" "$round" "$failed"
    done
  done
done
