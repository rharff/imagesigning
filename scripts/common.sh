#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

CONFIG_FILE="${IMGSIGN_CONFIG:-$SCRIPT_DIR/config.env}"
if [[ ! -f "$CONFIG_FILE" ]]; then
  printf 'Config tidak ditemukan: %s\nSalin scripts/config.env.example menjadi scripts/config.env lalu isi nilainya.\n' "$CONFIG_FILE" >&2
  exit 1
fi
set -a
# shellcheck source=/dev/null
source "$CONFIG_FILE"
set +a

: "${RESULTS_DIR:=$ROOT_DIR/results}"
: "${NS_K0:=ns-k0}"
: "${NS_K1:=ns-k1}"
: "${NS_K2:=ns-k2}"
: "${VERIFIER_NAMESPACE:=security}"
: "${VERIFIER_IMAGE:=ghcr.io/rharff/imagesigning/verifier:4}"
: "${VERIFIER_LABEL_K1:=imgsign-verifier-ecdsa}"
: "${VERIFIER_LABEL_K2:=imgsign-verifier-mldsa65}"
: "${VERIFIER_SELECTOR_K1:=app=$VERIFIER_LABEL_K1}"
: "${VERIFIER_SELECTOR_K2:=app=$VERIFIER_LABEL_K2}"
: "${VERIFIER_TIMEOUT_SECONDS:=30}"
: "${TLS_DAYS:=365}"
: "${GHCR_PULL_SECRET:=ghcr-pull}"
: "${POD_IMAGE_PULL_SECRET:=}"
: "${IMAGE_REPOSITORY:=ghcr.io/rharff/user-service}"
: "${SECURITY_TAG_PREFIX:=imgsign-exp}"
: "${SECURITY_RUNS:=10}"
: "${PERFORMANCE_ITERATIONS:=20}"
: "${PIPELINE_LEVELS:=3 5}"
: "${PIPELINE_ROUNDS:=20}"
: "${ADMISSION_LEVELS:=1 5 10}"
: "${ADMISSION_ROUNDS:=20}"
: "${ADMISSION_REQUESTS:=50}"
: "${JENKINS_POLL_SECONDS:=2}"
: "${JENKINS_TIMEOUT_SECONDS:=1800}"
: "${KUBECTL_TIMEOUT_SECONDS:=60}"
: "${JENKINS_URL:=}"
: "${JENKINS_USER:=}"
: "${JENKINS_TOKEN:=}"
: "${JENKINS_JOB_K0:=}"
: "${JENKINS_JOB_K1:=}"
: "${JENKINS_JOB_K2:=}"
: "${REGISTRY_USER:=}"
: "${REGISTRY_TOKEN:=}"
: "${GHCR_USER:=$REGISTRY_USER}"
: "${GHCR_TOKEN:=$REGISTRY_TOKEN}"
: "${IMGSIGN_BIN:=$(command -v imgsign || printf '%s' "$ROOT_DIR/imgsign")}"
: "${LEGIT_K0:=}"
: "${LEGIT_K1:=}"
: "${LEGIT_K2:=}"
: "${K1_PUBLIC_KEY:=keys/pub.pem}"
: "${K1_PRIVATE_KEY:=keys/priv.pem}"
: "${K2_PUBLIC_KEY:=keys-mldsa/pub.pem}"
: "${K2_PRIVATE_KEY:=keys-mldsa/priv.pem}"

export GHCR_USER GHCR_TOKEN

imgsign() {
  if [[ "$IMGSIGN_BIN" == */* ]]; then
    [[ -x "$IMGSIGN_BIN" ]] || die "imgsign executable tidak ditemukan: $IMGSIGN_BIN"
  else
    command -v "$IMGSIGN_BIN" >/dev/null 2>&1 || die "imgsign tidak ditemukan di PATH"
  fi
  "$IMGSIGN_BIN" "$@"
}

mkdir -p "$RESULTS_DIR"

die() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

need() {
  command -v "$1" >/dev/null 2>&1 || die "Perintah wajib tidak ditemukan: $1"
}

need_config() {
  local name
  for name in "$@"; do
    [[ -n "${!name:-}" ]] || die "Isi $name di $CONFIG_FILE"
  done
}

now_ms() {
  date +%s%3N
}

csv_row() {
  jq -nr --args '$ARGS.positional | @csv' -- "$@"
}

csv_init() {
  local file="$1" header="$2"
  if [[ ! -f "$file" ]]; then
    printf '%s\n' "$header" > "$file"
  fi
}

csv_has() {
  local file="$1" pattern="$2"
  [[ -f "$file" ]] && grep -Fq -- "$pattern" "$file"
}

csv_append() {
  local file="$1"
  shift
  printf '%s\n' "$(csv_row "$@")" >> "$file"
}

validate_digest_ref() {
  [[ "$1" =~ @sha256:[0-9a-f]{64}$ ]] || die "Referensi image harus berupa digest sha256: $1"
}

condition_namespace() {
  case "$1" in
    K0) printf '%s' "$NS_K0" ;;
    K1) printf '%s' "$NS_K1" ;;
    K2) printf '%s' "$NS_K2" ;;
    *) die "Kondisi tidak dikenal: $1" ;;
  esac
}

condition_image() {
  case "$1" in
    K0) printf '%s' "$LEGIT_K0" ;;
    K1) printf '%s' "$LEGIT_K1" ;;
    K2) printf '%s' "$LEGIT_K2" ;;
    *) die "Kondisi tidak dikenal: $1" ;;
  esac
}

condition_verifier_selector() {
  case "$1" in
    K1) printf '%s' "$VERIFIER_SELECTOR_K1" ;;
    K2) printf '%s' "$VERIFIER_SELECTOR_K2" ;;
    *) die "Tidak ada verifier untuk kondisi $1" ;;
  esac
}

condition_algorithm() {
  case "$1" in
    K1) printf 'ecdsa' ;;
    K2) printf 'mldsa65' ;;
    *) die "Tidak ada algoritma untuk kondisi $1" ;;
  esac
}

create_pod_dry_run() {
  local namespace="$1" name="$2" image="$3" output rc
  validate_digest_ref "$image"
  local pull_block=''
  if [[ -n "$POD_IMAGE_PULL_SECRET" ]]; then
    pull_block="  imagePullSecrets:
  - name: $POD_IMAGE_PULL_SECRET"
  fi

  local started ended
  started="$(now_ms)"
  set +e
  output="$(kubectl create --dry-run=server -f - --request-timeout="${KUBECTL_TIMEOUT_SECONDS}s" 2>&1 <<EOF
apiVersion: v1
kind: Pod
metadata:
  name: ${name}
  namespace: ${namespace}
spec:
${pull_block:+$pull_block$'\n'}  restartPolicy: Never
  containers:
  - name: experiment
    image: ${image}
EOF
)"
  rc=$?
  set -e
  ended="$(now_ms)"
  KUBECTL_OUTPUT="$output"
  KUBECTL_EXIT_CODE="$rc"
  KUBECTL_MS="$((ended - started))"

  if (( rc == 0 )); then
    KUBECTL_DECISION='allowed'
    KUBECTL_REASON=''
  elif [[ "$output" == *'rejected:'* ]]; then
    KUBECTL_DECISION='denied'
    KUBECTL_REASON="${output#*rejected:}"
    KUBECTL_REASON="${KUBECTL_REASON%%$'\n'*}"
    KUBECTL_REASON="${KUBECTL_REASON#"${KUBECTL_REASON%%[![:space:]]*}"}"
    KUBECTL_REASON="${KUBECTL_REASON%"${KUBECTL_REASON##*[![:space:]]}"}"
  else
    printf '%s\n' "$output" >&2
    die "kubectl dry-run gagal bukan karena penolakan verifier (exit $rc)"
  fi
}

verifier_log_json() {
  local selector="$1" output
  output="$(kubectl -n "$VERIFIER_NAMESPACE" logs -l "$selector" \
    --all-containers=true --since=24h 2>&1)" || {
    printf '%s\n' "$output" >&2
    die "Gagal membaca log verifier dengan selector: $selector"
  }
  printf '%s\n' "$output" | jq -R 'fromjson? | select(type == "object")'
}

verifier_metrics_for_pods() {
  local selector="$1" image="$2" pod_prefix="$3" logs
  logs="$(verifier_log_json "$selector")"
  printf '%s\n' "$logs" | jq -s --arg image "$image" --arg prefix "$pod_prefix" '
    [ .[] | select(.image == $image and (.pod | startswith($prefix))) ] as $rows
    | {
        count: ($rows | length),
        average: (if ($rows | length) == 0 then "" else
          ($rows | map(.duration_ms) | add) / ($rows | length) | tostring end),
        denied: ($rows | map(select(.decision == "deny")) | length),
        decisions: ($rows | map(.decision) | unique)
      }'
}

jenkins_ready() {
  need curl
  need jq
  need_config JENKINS_URL JENKINS_USER JENKINS_TOKEN
}

jenkins_job_url() {
  local job="$1" encoded
  encoded="$(jq -nr --arg job "$job" '$job | split("/") | map("job/" + (@uri)) | join("/")')"
  printf '%s/%s' "${JENKINS_URL%/}" "$encoded"
}

jenkins_trigger() {
  local job_url="$1" crumb_json crumb_field crumb headers code location
  crumb_json="$(curl -sS -u "$JENKINS_USER:$JENKINS_TOKEN" \
    -w $'\n%{http_code}' "${JENKINS_URL%/}/crumbIssuer/api/json")" || die "Tidak dapat menghubungi Jenkins crumb endpoint"
  code="${crumb_json##*$'\n'}"
  crumb_json="${crumb_json%$'\n'*}"
  crumb_field=''
  crumb=''
  if [[ "$code" == 200 ]]; then
    crumb_field="$(jq -r '.crumbRequestField // empty' <<<"$crumb_json")"
    crumb="$(jq -r '.crumb // empty' <<<"$crumb_json")"
  elif [[ "$code" != 404 ]]; then
    die "Crumb endpoint Jenkins mengembalikan HTTP $code"
  fi

  headers="$(mktemp)"
  local -a headers_args=()
  if [[ -n "$crumb_field" && -n "$crumb" ]]; then
    headers_args=(-H "$crumb_field: $crumb")
  fi
  code="$(curl -sS -u "$JENKINS_USER:$JENKINS_TOKEN" \
    "${headers_args[@]}" -D "$headers" -o /dev/null -w '%{http_code}' \
    -X POST "$job_url/build")" || {
      rm -f "$headers"
      die "Gagal memicu Jenkins job: $job_url"
    }
  location="$(sed -n 's/^[Ll]ocation: *//p' "$headers" | tr -d '\r' | tail -n 1)"
  rm -f "$headers"
  [[ "$code" == 201 || "$code" == 200 ]] || die "Trigger Jenkins mengembalikan HTTP $code untuk $job_url"
  [[ -n "$location" ]] || die "Jenkins tidak mengembalikan URL queue untuk $job_url"
  if [[ "$location" != http* ]]; then
    location="${JENKINS_URL%/}/${location#/}"
  fi
  printf '%s' "$location"
}

jenkins_wait_build_start() {
  local queue_url="$1" deadline queue_json number build_url
  deadline="$(( $(date +%s) + JENKINS_TIMEOUT_SECONDS ))"
  while :; do
    (( $(date +%s) < deadline )) || die "Timeout menunggu Jenkins build mulai: $queue_url"
    queue_json="$(curl -fsS -u "$JENKINS_USER:$JENKINS_TOKEN" "${queue_url%/}/api/json")" ||
      die "Gagal membaca Jenkins queue: $queue_url"
    if [[ "$(jq -r '.cancelled // false' <<<"$queue_json")" == true ]]; then
      die "Build Jenkins dibatalkan saat masih di queue: $queue_url"
    fi
    number="$(jq -r '.executable.number // empty' <<<"$queue_json")"
    build_url="$(jq -r '.executable.url // empty' <<<"$queue_json")"
    if [[ -n "$number" && -n "$build_url" ]]; then
      JENKINS_STARTED_BUILD_NUMBER="$number"
      JENKINS_STARTED_BUILD_URL="$build_url"
      return 0
    fi
    sleep "$JENKINS_POLL_SECONDS"
  done
}

jenkins_wait_build_details() {
  local number="$1" build_url="$2" deadline build_json building
  deadline="$(( $(date +%s) + JENKINS_TIMEOUT_SECONDS ))"
  if [[ "$build_url" == "${JENKINS_URL%/}"* ]]; then
    :
  elif [[ "$build_url" == http* ]]; then
    build_url_path="$(sed -E 's#^https?://[^/]+##' <<<"$build_url")"
    build_url="${JENKINS_URL%/}${build_url_path}"
  else
    build_url="${JENKINS_URL%/}/${build_url#/}"
  fi
  build_url="${build_url%/}"
  while :; do
    (( $(date +%s) < deadline )) || die "Timeout menunggu Jenkins build #$number"
    build_json="$(curl -fsS -u "$JENKINS_USER:$JENKINS_TOKEN" \
      "${build_url}/api/json?tree=number,timestamp,duration,result,building")" ||
      die "Gagal membaca Jenkins build #$number"
    building="$(jq -r '.building // false' <<<"$build_json")"
    if [[ "$building" == false ]]; then
      JENKINS_BUILD_NUMBER="$number"
      JENKINS_BUILD_JSON="$build_json"
      JENKINS_BUILD_URL="$build_url"
      return 0
    fi
    sleep "$JENKINS_POLL_SECONDS"
  done
}

jenkins_wait_build() {
  local queue_url="$1" deadline queue_json number build_url
  deadline="$(( $(date +%s) + JENKINS_TIMEOUT_SECONDS ))"
  number=''
  build_url=''
  while [[ -z "$number" || -z "$build_url" ]]; do
    (( $(date +%s) < deadline )) || die "Timeout menunggu build keluar dari Jenkins queue: $queue_url"
    queue_json="$(curl -fsS -u "$JENKINS_USER:$JENKINS_TOKEN" "${queue_url%/}/api/json")" ||
      die "Gagal membaca Jenkins queue: $queue_url"
    if [[ "$(jq -r '.cancelled // false' <<<"$queue_json")" == true ]]; then
      die "Build Jenkins dibatalkan saat masih di queue: $queue_url"
    fi
    number="$(jq -r '.executable.number // empty' <<<"$queue_json")"
    build_url="$(jq -r '.executable.url // empty' <<<"$queue_json")"
    [[ -n "$number" && -n "$build_url" ]] || sleep "$JENKINS_POLL_SECONDS"
  done
  jenkins_wait_build_details "$number" "$build_url"
}

jenkins_stages_json() {
  local build_url="$1"
  curl -fsS -u "$JENKINS_USER:$JENKINS_TOKEN" "${build_url}/wfapi/describe"
}

append_stage_rows() {
  local file="$1" iteration="$2" condition="$3" build_number="$4" stages_json="$5"
  local rows
  rows="$(jq -r --arg iteration "$iteration" --arg condition "$condition" \
    --arg build "$build_number" '
    def walk:
      . as $stage
      | {name: $stage.name, duration: ($stage.durationMillis // 0)},
        (($stage.stages // $stage.children // $stage.stageFlowNodes // [])[]? | walk);
    [.stages[]? | walk][]
    | [ $iteration, $condition, $build, .name, (.duration | tostring) ] | @csv
  ' <<<"$stages_json")" || die "Gagal membaca daftar Jenkins stages"
  if [[ -n "$rows" ]] && ! csv_has "$file" "\"$iteration\",\"$condition\",\"$build_number\","; then
    printf '%s\n' "$rows" >> "$file"
  fi
}

image_digest_from_ref() {
  local ref="$1"
  validate_digest_ref "$ref"
  printf '%s' "$ref"
}

file_size() {
  [[ -f "$1" ]] || die "File tidak ditemukan: $1"
  wc -c < "$1" | tr -d '[:space:]'
}

