#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == "--help" ]]; then
  cat <<'HELP'
Usage: scripts/run-performance.sh

Menjalankan job Jenkins K0/K1/K2 berurutan sebanyak PERFORMANCE_ITERATIONS.
Urutan kondisi diseimbangkan antar-iterasi.
Menyimpan performance.csv, stages.csv, dan size.csv di results/.
HELP
  exit 0
fi
[[ $# == 0 ]] || { printf 'Argumen tidak dikenal: %s\n' "$*" >&2; exit 2; }
# shellcheck source=common.sh
source "$SCRIPT_DIR/common.sh"

need kubectl
need curl
need jq
need_config JENKINS_URL JENKINS_USER JENKINS_TOKEN \
  JENKINS_JOB_K0 JENKINS_JOB_K1 JENKINS_JOB_K2 \
  LEGIT_K0 LEGIT_K1 LEGIT_K2
[[ "$PERFORMANCE_ITERATIONS" =~ ^[1-9][0-9]*$ ]] ||
  die "PERFORMANCE_ITERATIONS harus integer positif"

performance_file="$RESULTS_DIR/performance.csv"
stages_file="$RESULTS_DIR/stages.csv"
size_file="$RESULTS_DIR/size.csv"
csv_init "$performance_file" 'iteration,condition,build_number,image_ref,build_start_ms,build_end_ms,pipeline_ms,apply_ms,admission_ms,decision'
csv_init "$stages_file" 'iteration,condition,build_number,stage,duration_ms'
csv_init "$size_file" 'iteration,condition,image_ref,signature_raw_bytes,signature_base64_bytes,public_key_bytes,private_key_bytes,payload_bytes,manifest_bytes,config_bytes,layer_bytes,index_bytes,total_artifact_bytes'

jenkins_ready

condition_job() {
  case "$1" in
    K0) printf '%s' "$JENKINS_JOB_K0" ;;
    K1) printf '%s' "$JENKINS_JOB_K1" ;;
    K2) printf '%s' "$JENKINS_JOB_K2" ;;
  esac
}

conditions=(K0 K1 K2)
for ((iteration = 1; iteration <= PERFORMANCE_ITERATIONS; iteration++)); do
  condition_offset=$(((iteration - 1) % ${#conditions[@]}))
  for ((condition_index = 0; condition_index < ${#conditions[@]}; condition_index++)); do
    condition="${conditions[$(((condition_index + condition_offset) % ${#conditions[@]}))]}"
    pattern="\"$iteration\",\"$condition\","
    if csv_has "$performance_file" "$pattern"; then
      continue
    fi

    job_url="$(jenkins_job_url "$(condition_job "$condition")")"
    queue_url="$(jenkins_trigger "$job_url")"
    jenkins_wait_build "$queue_url"
    build_number="$JENKINS_BUILD_NUMBER"
    build_json="$JENKINS_BUILD_JSON"
    build_url="$JENKINS_BUILD_URL"
    result="$(jq -r '.result // "UNKNOWN"' <<<"$build_json")"
    [[ "$result" == SUCCESS ]] || die "$condition Jenkins build #$build_number berstatus $result"

    stages_json="$(jenkins_stages_json "$build_url")"
    build_start_ms="$(jq -r '.timestamp // empty' <<<"$build_json")"
    build_duration_ms="$(jq -r '.duration // empty' <<<"$build_json")"
    pipeline_ms="$(jq -r '.durationMillis // empty' <<<"$stages_json")"
    [[ "$pipeline_ms" =~ ^[0-9]+$ ]] || pipeline_ms="$build_duration_ms"
    [[ "$build_start_ms" =~ ^[0-9]+$ && "$build_duration_ms" =~ ^[0-9]+$ ]] ||
      die "Timestamp/duration tidak valid dari Jenkins build #$build_number"
    build_end_ms="$((build_start_ms + build_duration_ms))"
    append_stage_rows "$stages_file" "$iteration" "$condition" "$build_number" "$stages_json"

    console="$(curl -fsS -u "$JENKINS_USER:$JENKINS_TOKEN" "${build_url}/consoleText")" ||
      die "Gagal mengambil consoleText Jenkins build #$build_number"
    image_ref="$(grep -F 'IMAGE_REF set to:' <<<"$console" | tail -n 1 |
      sed 's/.*IMAGE_REF set to:[[:space:]]*//' | tr -d '\r')"
    [[ -n "$image_ref" ]] || die "IMAGE_REF tidak ditemukan di consoleText build #$build_number"
    validate_digest_ref "$image_ref"

    namespace="$(condition_namespace "$condition")"
    pod_name="imgsign-perf-${condition,,}-${iteration}"
    create_pod_dry_run "$namespace" "$pod_name" "$image_ref"
    apply_ms="$KUBECTL_MS"
    kubectl_decision="$KUBECTL_DECISION"
    admission_ms=''
    decision="not_applicable"
    if [[ "$condition" != K0 ]]; then
      selector="$(condition_verifier_selector "$condition")"
      metrics="$(verifier_metrics_for_pods "$selector" "$image_ref" "$pod_name")"
      if [[ "$(jq -r '.count' <<<"$metrics")" -gt 0 ]]; then
        admission_ms="$(jq -r '.average' <<<"$metrics")"
        decision="$(jq -r '.decisions | join("+")' <<<"$metrics")"
      else
        decision="missing_verifier_log"
      fi
      [[ "$kubectl_decision" == allowed ]] ||
        printf 'PERINGATAN: image hasil Jenkins %s ditolak pada %s: %s\n' \
          "$image_ref" "$condition" "$KUBECTL_REASON" >&2
    fi

    if [[ "$condition" != K0 ]] &&
      ! csv_has "$size_file" "\"$iteration\",\"$condition\","; then
      algorithm="$(condition_algorithm "$condition")"
      if [[ "$condition" == K1 ]]; then
        public_key="$K1_PUBLIC_KEY"
        private_key="$K1_PRIVATE_KEY"
      else
        public_key="$K2_PUBLIC_KEY"
        private_key="$K2_PRIVATE_KEY"
      fi
      report="$RESULTS_DIR/.verify-detail-${condition}-${iteration}.json"
      if ! imgsign verify-detail --alg "$algorithm" --pub "$public_key" \
        --priv "$private_key" "$image_ref" > "$report"; then
        cat "$report" >&2
        rm -f "$report"
        die "imgsign verify-detail gagal untuk $condition build #$build_number"
      fi
      candidate="$(jq -c '[.candidates[] | select(.foreign == false)][0] // empty' "$report")"
      [[ -n "$candidate" ]] || { rm -f "$report"; die "Signature artifact tidak ditemukan: $image_ref"; }
      csv_append "$size_file" "$iteration" "$condition" "$image_ref" \
        "$(jq -r '.signature_raw_bytes' <<<"$candidate")" \
        "$(jq -r '.signature_base64_bytes' <<<"$candidate")" \
        "$(jq -r '.key.file_bytes' "$report")" \
        "$(jq -r '.private_key.bytes // ""' "$report")" \
        "$(jq -r '.payload_json_bytes' <<<"$candidate")" \
        "$(jq -r '.manifest_bytes' <<<"$candidate")" \
        "$(jq -r '.config_bytes' <<<"$candidate")" \
        "$(jq -r '.layer_bytes' <<<"$candidate")" \
        "$(jq -r '.index_bytes' <<<"$candidate")" \
        "$(jq -r '.total_artifact_bytes' <<<"$candidate")"
      rm -f "$report"
    fi

    csv_append "$performance_file" "$iteration" "$condition" "$build_number" \
      "$image_ref" "$build_start_ms" "$build_end_ms" "$pipeline_ms" "$apply_ms" \
      "$admission_ms" "$decision"
    printf 'Iterasi %s %s selesai: build #%s, pipeline %s ms, apply %s ms\n' \
      "$iteration" "$condition" "$build_number" "$pipeline_ms" "$apply_ms"
  done
done
