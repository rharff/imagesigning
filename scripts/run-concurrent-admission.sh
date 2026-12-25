#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

run_worker() {
  local condition="$1" level="$2" round="$3" request="$4" image="$5" out_dir="$6"
  local namespace pod_name
  namespace="$(condition_namespace "$condition")"
  pod_name="imgsign-adm-${condition,,}-${level}-${round}-${request}"
  create_pod_dry_run "$namespace" "$pod_name" "$image"
  csv_row "$condition" "$level" "$round" "$request" \
    "$WORKER_START_MS" "$((WORKER_START_MS + KUBECTL_MS))" \
    "$KUBECTL_EXIT_CODE" "$KUBECTL_DECISION" "$KUBECTL_REASON" > "$out_dir/$request.csv"
}

if [[ "${1:-}" == "--help" ]]; then
  cat <<'HELP'
Usage: scripts/run-concurrent-admission.sh

Menjalankan dry-run admission untuk image sah K1/K2 dengan tingkat paralel
ADMISSION_LEVELS, ADMISSION_REQUESTS per putaran, selama ADMISSION_ROUNDS.
Sebelum tiap level concurrency, satu gelombang warm-up (sebanyak C request)
dijalankan dan dicatat terpisah di admission-warmup.csv.
Urutan kondisi dan level pengukuran diseimbangkan antar-putaran.
Hasil pengukuran ditulis ke admission.csv, windows.csv, dan admission-rounds.csv.
HELP
  exit 0
fi

if [[ "${1:-}" == "--worker" ]]; then
  shift
  # shellcheck source=common.sh
  source "$SCRIPT_DIR/common.sh"
  need kubectl
  [[ $# == 6 ]] || die "Worker arguments tidak lengkap"
  WORKER_START_MS="$(now_ms)"
  run_worker "$@"
  exit 0
fi

[[ $# == 0 ]] || { printf 'Argumen tidak dikenal: %s\n' "$*" >&2; exit 2; }
# shellcheck source=common.sh
source "$SCRIPT_DIR/common.sh"
need kubectl
need jq
need xargs
need_config LEGIT_K1 LEGIT_K2
[[ "$ADMISSION_ROUNDS" =~ ^[1-9][0-9]*$ ]] || die "ADMISSION_ROUNDS harus integer positif"
[[ "$ADMISSION_REQUESTS" =~ ^[1-9][0-9]*$ ]] || die "ADMISSION_REQUESTS harus integer positif"

admission_file="$RESULTS_DIR/admission.csv"
warmup_file="$RESULTS_DIR/admission-warmup.csv"
windows_file="$RESULTS_DIR/windows.csv"
rounds_file="$RESULTS_DIR/admission-rounds.csv"
csv_init "$admission_file" 'condition,level,round,request,start_ms,end_ms,exit_code,decision,reason'
csv_init "$warmup_file" 'condition,level,round,request,start_ms,end_ms,exit_code,decision,reason'
csv_init "$windows_file" 'test,condition,level,round,start_ms,end_ms'
csv_init "$rounds_file" 'condition,level,round,denied_valid_image,average_duration_ms,decision_log_count'

read -r -a levels <<< "$ADMISSION_LEVELS"
conditions=(K1 K2)
[[ ${#levels[@]} -gt 0 ]] || die "ADMISSION_LEVELS tidak boleh kosong"
for condition in "${conditions[@]}"; do
  image="$(condition_image "$condition")"
  validate_digest_ref "$image"
  for level in "${levels[@]}"; do
    [[ "$level" =~ ^[1-9][0-9]*$ ]] || die "ADMISSION_LEVELS memuat nilai tidak valid: $level"

    warmup_complete=true
    for ((request = 1; request <= level; request++)); do
      warmup_pattern="\"$condition\",\"$level\",\"warmup\",\"$request\","
      if ! csv_has "$warmup_file" "$warmup_pattern"; then
        warmup_complete=false
      fi
    done
    if [[ "$warmup_complete" != true ]]; then
      if csv_has "$admission_file" "\"$condition\",\"$level\","; then
        printf 'PERINGATAN: pengukuran %s C=%s sudah dimulai tanpa warm-up; tidak menjalankan warm-up terlambat.\n' \
          "$condition" "$level" >&2
      else
        tmp_dir="$(mktemp -d)"
        trap 'rm -rf "$tmp_dir"' EXIT
        missing_warmup=()
        for ((request = 1; request <= level; request++)); do
          warmup_pattern="\"$condition\",\"$level\",\"warmup\",\"$request\","
          if ! csv_has "$warmup_file" "$warmup_pattern"; then
            missing_warmup+=("$request")
          fi
        done
        if ((${#missing_warmup[@]} > 0)); then
          printf '%s\n' "${missing_warmup[@]}" |
            xargs -r -P "$level" -I{} bash "$SCRIPT_DIR/run-concurrent-admission.sh" \
              --worker "$condition" "$level" warmup '{}' "$image" "$tmp_dir"
        fi

        for ((request = 1; request <= level; request++)); do
          row_file="$tmp_dir/$request.csv"
          if [[ -f "$row_file" ]]; then
            printf '%s\n' "$(cat "$row_file")" >> "$warmup_file"
          fi
        done

        missing_warmup=()
        for ((request = 1; request <= level; request++)); do
          warmup_pattern="\"$condition\",\"$level\",\"warmup\",\"$request\","
          if ! csv_has "$warmup_file" "$warmup_pattern"; then
            missing_warmup+=("$request")
          fi
        done
        ((${#missing_warmup[@]} == 0)) ||
          die "Warm-up tidak lengkap untuk $condition C=$level"
        printf 'Warm-up %s C=%s selesai (%s request); tidak termasuk hasil pengukuran.\n' \
          "$condition" "$level" "$level"
        rm -rf "$tmp_dir"
        trap - EXIT
      fi
    fi
    denied_warmup="$(awk -F, -v c="\"$condition\"" -v l="\"$level\"" '
      NR > 1 && $1 == c && $2 == l && $3 == "\"warmup\"" && $8 == "\"denied\"" {
        denied++
      }
      END { print denied + 0 }
    ' "$warmup_file")"
    ((denied_warmup == 0)) ||
      die "Warm-up image sah ditolak untuk $condition C=$level"
  done
done

for ((round = 1; round <= ADMISSION_ROUNDS; round++)); do
  level_offset=$(((round - 1) % ${#levels[@]}))
  for ((level_index = 0; level_index < ${#levels[@]}; level_index++)); do
    level="${levels[$(((level_index + level_offset) % ${#levels[@]}))]}"
    condition_offset=$(((round - 1 + level_index) % ${#conditions[@]}))
    for ((condition_index = 0; condition_index < ${#conditions[@]}; condition_index++)); do
      condition="${conditions[$(((condition_index + condition_offset) % ${#conditions[@]}))]}"
      image="$(condition_image "$condition")"
      selector="$(condition_verifier_selector "$condition")"
      window_pattern="\"concurrent-admission\",\"$condition\",\"$level\",\"$round\","
      round_pattern="\"$condition\",\"$level\",\"$round\","
      if csv_has "$windows_file" "$window_pattern" &&
        csv_has "$rounds_file" "$round_pattern"; then
        continue
      fi

      tmp_dir="$(mktemp -d)"
      trap 'rm -rf "$tmp_dir"' EXIT
      missing=()
      for ((request = 1; request <= ADMISSION_REQUESTS; request++)); do
        pattern="\"$condition\",\"$level\",\"$round\",\"$request\","
        if ! csv_has "$admission_file" "$pattern"; then
          missing+=("$request")
        fi
      done
      if ((${#missing[@]} > 0)); then
        printf '%s\n' "${missing[@]}" |
          xargs -r -P "$level" -I{} bash "$SCRIPT_DIR/run-concurrent-admission.sh" \
            --worker "$condition" "$level" "$round" '{}' "$image" "$tmp_dir"
      fi

      for ((request = 1; request <= ADMISSION_REQUESTS; request++)); do
        row_file="$tmp_dir/$request.csv"
        if [[ -f "$row_file" ]]; then
          printf '%s\n' "$(cat "$row_file")" >> "$admission_file"
        fi
      done

      read -r start_ms end_ms denied <<EOF
$(awk -F, -v c="\"$condition\"" -v l="\"$level\"" -v r="\"$round\"" '
  NR > 1 && $1 == c && $2 == l && $3 == r {
    gsub(/"/, "", $5); gsub(/"/, "", $6); gsub(/"/, "", $8)
    if (!seen || $5 + 0 < min) min = $5 + 0
    if (!seen || $6 + 0 > max) max = $6 + 0
    seen = 1
    if ($8 == "denied") denied++
  }
  END { if (seen) printf "%d %d %d\n", min, max, denied }
' "$admission_file")
EOF
      [[ -n "${start_ms:-}" && -n "${end_ms:-}" ]] || die "Tidak ada hasil request untuk $condition level=$level round=$round"
      metrics="$(verifier_metrics_for_pods "$selector" "$image" \
        "imgsign-adm-${condition,,}-${level}-${round}-")"
      average="$(jq -r '.average' <<<"$metrics")"
      count="$(jq -r '.count' <<<"$metrics")"
      if ! csv_has "$windows_file" "$window_pattern"; then
        csv_append "$windows_file" 'concurrent-admission' "$condition" "$level" \
          "$round" "$start_ms" "$end_ms"
      fi
      csv_append "$rounds_file" "$condition" "$level" "$round" "$denied" "$average" "$count"
      printf 'Admission %s C=%s putaran %s selesai: ditolak=%s/%s, rata-rata verifier=%s ms\n' \
        "$condition" "$level" "$round" "$denied" "$ADMISSION_REQUESTS" \
        "${average:-tidak ada log}"
      rm -rf "$tmp_dir"
      trap - EXIT
    done
  done
done
