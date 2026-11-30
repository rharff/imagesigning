#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == "--help" ]]; then
  cat <<'HELP'
Usage: scripts/setup-jenkins-jobs.sh

Membuat atau memperbarui tiga Jenkins Pipeline job di root Jenkins:
  JENKINS_JOB_K0 -> jenkins/Jenkinsfile.k0
  JENKINS_JOB_K1 -> jenkins/Jenkinsfile.k1
  JENKINS_JOB_K2 -> jenkins/Jenkinsfile.k2

Job membaca Jenkinsfile dari JENKINSFILE_REPO_URL dan JENKINSFILE_BRANCH.
Perintah ini hanya mengonfigurasi job; tidak menjalankan build.
HELP
  exit 0
fi
[[ $# == 0 ]] || { printf 'Argumen tidak dikenal: %s\n' "$*" >&2; exit 2; }

# shellcheck source=common.sh
source "$SCRIPT_DIR/common.sh"
need curl
need jq
need_config JENKINS_URL JENKINS_USER JENKINS_TOKEN \
  JENKINS_JOB_K0 JENKINS_JOB_K1 JENKINS_JOB_K2 \
  JENKINSFILE_REPO_URL JENKINSFILE_BRANCH

for name in "$JENKINS_JOB_K0" "$JENKINS_JOB_K1" "$JENKINS_JOB_K2"; do
  [[ "$name" =~ ^[A-Za-z0-9_.-]+$ ]] ||
    die "Setup ini membuat job root; nama job harus sederhana tanpa slash: $name"
done
[[ "$JENKINS_JOB_K0" != "$JENKINS_JOB_K1" &&
   "$JENKINS_JOB_K0" != "$JENKINS_JOB_K2" &&
   "$JENKINS_JOB_K1" != "$JENKINS_JOB_K2" ]] ||
  die "Nama JENKINS_JOB_K0/K1/K2 harus berbeda"

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

escape_xml() {
  jq -nr --arg value "$1" '$value | @html'
}

crumb_json="$(curl -sS -u "$JENKINS_USER:$JENKINS_TOKEN" \
  -w $'\n%{http_code}' "${JENKINS_URL%/}/crumbIssuer/api/json")" ||
  die "Tidak dapat menghubungi Jenkins crumb endpoint"
http_code="${crumb_json##*$'\n'}"
crumb_json="${crumb_json%$'\n'*}"
crumb_field=''
crumb=''
if [[ "$http_code" == 200 ]]; then
  crumb_field="$(jq -r '.crumbRequestField // empty' <<<"$crumb_json")"
  crumb="$(jq -r '.crumb // empty' <<<"$crumb_json")"
elif [[ "$http_code" != 404 ]]; then
  die "Crumb endpoint Jenkins mengembalikan HTTP $http_code"
fi

post_xml() {
  local url="$1" xml_file="$2" response_file="$3" code
  local -a headers=()
  if [[ -n "$crumb_field" && -n "$crumb" ]]; then
    headers=(-H "$crumb_field: $crumb")
  fi
  code="$(curl -sS -u "$JENKINS_USER:$JENKINS_TOKEN" \
    "${headers[@]}" -H 'Content-Type: application/xml' \
    -o "$response_file" -w '%{http_code}' \
    --data-binary "@$xml_file" "$url")" ||
    die "Request Jenkins gagal: $url"
  [[ "$code" == 200 || "$code" == 201 ]] ||
    die "Jenkins mengembalikan HTTP $code saat mengatur job"
}

configure_job() {
  local condition="$1" job="$2" script_path="$3"
  local job_url="${JENKINS_URL%/}/job/${job}" status body
  local repo_xml branch_xml credentials_xml path_xml
  repo_xml="$(escape_xml "$JENKINSFILE_REPO_URL")"
  branch_xml="$(escape_xml "$JENKINSFILE_BRANCH")"
  path_xml="$(escape_xml "$script_path")"
  credentials_xml="$(escape_xml "${JENKINSFILE_SCM_CREDENTIALS_ID:-}")"

  cat > "$tmp_dir/config.xml" <<EOF
<?xml version='1.1' encoding='UTF-8'?>
<flow-definition plugin="workflow-job">
  <description>Image signing experiment ${condition}</description>
  <keepDependencies>false</keepDependencies>
  <properties/>
  <definition class="org.jenkinsci.plugins.workflow.cps.CpsScmFlowDefinition" plugin="workflow-cps">
    <scm class="hudson.plugins.git.GitSCM" plugin="git">
      <configVersion>2</configVersion>
      <userRemoteConfigs>
        <hudson.plugins.git.UserRemoteConfig>
          <url>${repo_xml}</url>
          <credentialsId>${credentials_xml}</credentialsId>
        </hudson.plugins.git.UserRemoteConfig>
      </userRemoteConfigs>
      <branches>
        <hudson.plugins.git.BranchSpec>
          <name>${branch_xml}</name>
        </hudson.plugins.git.BranchSpec>
      </branches>
      <doGenerateSubmoduleConfigurations>false</doGenerateSubmoduleConfigurations>
      <submoduleCfg class="list"/>
      <extensions/>
    </scm>
    <scriptPath>${path_xml}</scriptPath>
    <lightweight>true</lightweight>
  </definition>
  <triggers/>
  <disabled>false</disabled>
  <concurrentBuild>true</concurrentBuild>
</flow-definition>
EOF

  body="$tmp_dir/job.json"
  status="$(curl -sS -u "$JENKINS_USER:$JENKINS_TOKEN" \
    -o "$body" -w '%{http_code}' "${job_url}/api/json")" ||
    die "Gagal memeriksa Jenkins job $job"
  case "$status" in
    200)
      post_xml "${job_url}/config.xml" "$tmp_dir/config.xml" "$tmp_dir/response"
      printf 'Job %s diperbarui memakai %s\n' "$job" "$script_path"
      ;;
    404)
      post_xml "${JENKINS_URL%/}/createItem?name=${job}" \
        "$tmp_dir/config.xml" "$tmp_dir/response"
      printf 'Job %s dibuat memakai %s\n' "$job" "$script_path"
      ;;
    *)
      die "Pemeriksaan job $job mengembalikan HTTP $status"
      ;;
  esac
}

configure_job K0 "$JENKINS_JOB_K0" 'jenkins/Jenkinsfile.k0'
configure_job K1 "$JENKINS_JOB_K1" 'jenkins/Jenkinsfile.k1'
configure_job K2 "$JENKINS_JOB_K2" 'jenkins/Jenkinsfile.k2'
printf 'Konfigurasi job selesai. Tidak ada build yang dijalankan.\n'
