#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == "--help" ]]; then
  cat <<'HELP'
Usage: scripts/setup-env.sh

Membuat namespace eksperimen K0/K1/K2, sertifikat TLS sementara, dua
deployment/service verifier, dan dua ValidatingWebhookConfiguration.
Manifest dan sertifikat hanya disimpan sementara; namespace verifier memakai
VERIFIER_NAMESPACE dari scripts/config.env.
HELP
  exit 0
fi
[[ $# == 0 ]] || { printf 'Argumen tidak dikenal: %s\n' "$*" >&2; exit 2; }
# shellcheck source=common.sh
source "$SCRIPT_DIR/common.sh"

need kubectl
need jq
need openssl
need_config VERIFIER_IMAGE K1_PUBLIC_KEY K2_PUBLIC_KEY
[[ -f "$K1_PUBLIC_KEY" ]] || die "Public key K1 tidak ditemukan: $K1_PUBLIC_KEY"
[[ -f "$K2_PUBLIC_KEY" ]] || die "Public key K2 tidak ditemukan: $K2_PUBLIC_KEY"
[[ "$TLS_DAYS" =~ ^[1-9][0-9]*$ ]] || die "TLS_DAYS harus integer positif"
[[ "$VERIFIER_TIMEOUT_SECONDS" =~ ^[1-9][0-9]*$ ]] || die "VERIFIER_TIMEOUT_SECONDS harus integer positif"

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

for namespace in "$NS_K0" "$NS_K1" "$NS_K2" "$VERIFIER_NAMESPACE"; do
  kubectl create namespace "$namespace" --dry-run=client -o yaml | kubectl apply -f -
done
kubectl label namespace "$NS_K1" imgsign-enforce=ecdsa --overwrite
kubectl label namespace "$NS_K2" imgsign-enforce=mldsa65 --overwrite
if kubectl get namespace "$NS_K0" -o json |
  jq -e '.metadata.labels["imgsign-enforce"] != null' >/dev/null; then
  kubectl label namespace "$NS_K0" imgsign-enforce-
fi

service_k1="imgsign-verifier-ecdsa"
service_k2="imgsign-verifier-mldsa65"
openssl req -x509 -newkey rsa:4096 -nodes -days "$TLS_DAYS" \
  -keyout "$tmp_dir/verifier.key" -out "$tmp_dir/verifier.crt" \
  -subj "/CN=${service_k1}.${VERIFIER_NAMESPACE}.svc" \
  -addext "subjectAltName=DNS:${service_k1}.${VERIFIER_NAMESPACE}.svc,DNS:${service_k1}.${VERIFIER_NAMESPACE}.svc.cluster.local,DNS:${service_k2}.${VERIFIER_NAMESPACE}.svc,DNS:${service_k2}.${VERIFIER_NAMESPACE}.svc.cluster.local"
ca_bundle="$(openssl base64 -A -in "$tmp_dir/verifier.crt")"

kubectl -n "$VERIFIER_NAMESPACE" create secret tls imgsign-verifier-tls \
  --cert="$tmp_dir/verifier.crt" --key="$tmp_dir/verifier.key" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$VERIFIER_NAMESPACE" create secret generic imgsign-public-key-ecdsa \
  --from-file=pub.pem="$K1_PUBLIC_KEY" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$VERIFIER_NAMESPACE" create secret generic imgsign-public-key-mldsa65 \
  --from-file=pub.pem="$K2_PUBLIC_KEY" --dry-run=client -o yaml | kubectl apply -f -

pull_secret_block=''
registry_env_block=''
if [[ -n "$REGISTRY_USER" || -n "$REGISTRY_TOKEN" ]]; then
  need_config REGISTRY_USER REGISTRY_TOKEN
  registry_host="${IMAGE_REPOSITORY%%/*}"
  kubectl -n "$VERIFIER_NAMESPACE" create secret generic ghcr-credentials \
    --from-literal=username="$REGISTRY_USER" \
    --from-literal=token="$REGISTRY_TOKEN" \
    --dry-run=client -o yaml | kubectl apply -f -
  kubectl -n "$VERIFIER_NAMESPACE" create secret docker-registry "$GHCR_PULL_SECRET" \
    --docker-server="$registry_host" --docker-username="$REGISTRY_USER" \
    --docker-password="$REGISTRY_TOKEN" --dry-run=client -o yaml | kubectl apply -f -
  : "${POD_IMAGE_PULL_SECRET:=$GHCR_PULL_SECRET}"
  printf -v registry_env_block '            - name: GHCR_USER\n              valueFrom:\n                secretKeyRef:\n                  name: ghcr-credentials\n                  key: username\n            - name: GHCR_TOKEN\n              valueFrom:\n                secretKeyRef:\n                  name: ghcr-credentials\n                  key: token'
fi
if [[ -n "$POD_IMAGE_PULL_SECRET" ]]; then
  printf -v pull_secret_block '      imagePullSecrets:\n        - name: %s' "$POD_IMAGE_PULL_SECRET"
fi

cat > "$tmp_dir/resources.yaml" <<EOF
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ${service_k1}
  namespace: ${VERIFIER_NAMESPACE}
spec:
  replicas: 1
  selector:
    matchLabels:
      app: ${VERIFIER_LABEL_K1}
  template:
    metadata:
      labels:
        app: ${VERIFIER_LABEL_K1}
    spec:
${pull_secret_block}
      containers:
        - name: verifier
          image: ${VERIFIER_IMAGE}
          imagePullPolicy: IfNotPresent
          ports:
            - name: https
              containerPort: 8443
          env:
            - name: TLS_CERT_FILE
              value: /tls/tls.crt
            - name: TLS_KEY_FILE
              value: /tls/tls.key
            - name: IMGSIGN_PUBLIC_KEY_FILE
              value: /keys/pub.pem
${registry_env_block}
          volumeMounts:
            - name: tls
              mountPath: /tls
              readOnly: true
            - name: public-key
              mountPath: /keys
              readOnly: true
      volumes:
        - name: tls
          secret:
            secretName: imgsign-verifier-tls
        - name: public-key
          secret:
            secretName: imgsign-public-key-ecdsa
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ${service_k2}
  namespace: ${VERIFIER_NAMESPACE}
spec:
  replicas: 1
  selector:
    matchLabels:
      app: ${VERIFIER_LABEL_K2}
  template:
    metadata:
      labels:
        app: ${VERIFIER_LABEL_K2}
    spec:
${pull_secret_block}
      containers:
        - name: verifier
          image: ${VERIFIER_IMAGE}
          imagePullPolicy: IfNotPresent
          ports:
            - name: https
              containerPort: 8443
          env:
            - name: TLS_CERT_FILE
              value: /tls/tls.crt
            - name: TLS_KEY_FILE
              value: /tls/tls.key
            - name: IMGSIGN_PUBLIC_KEY_FILE
              value: /keys/pub.pem
${registry_env_block}
          volumeMounts:
            - name: tls
              mountPath: /tls
              readOnly: true
            - name: public-key
              mountPath: /keys
              readOnly: true
      volumes:
        - name: tls
          secret:
            secretName: imgsign-verifier-tls
        - name: public-key
          secret:
            secretName: imgsign-public-key-mldsa65
---
apiVersion: v1
kind: Service
metadata:
  name: ${service_k1}
  namespace: ${VERIFIER_NAMESPACE}
spec:
  selector:
    app: ${VERIFIER_LABEL_K1}
  ports:
    - name: https
      port: 443
      targetPort: https
---
apiVersion: v1
kind: Service
metadata:
  name: ${service_k2}
  namespace: ${VERIFIER_NAMESPACE}
spec:
  selector:
    app: ${VERIFIER_LABEL_K2}
  ports:
    - name: https
      port: 443
      targetPort: https
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingWebhookConfiguration
metadata:
  name: ${service_k1}
webhooks:
  - name: ecdsa.imgsign.security.example
    admissionReviewVersions: [v1]
    sideEffects: None
    failurePolicy: Fail
    timeoutSeconds: ${VERIFIER_TIMEOUT_SECONDS}
    clientConfig:
      service:
        name: ${service_k1}
        namespace: ${VERIFIER_NAMESPACE}
        path: /validate
        port: 443
      caBundle: ${ca_bundle}
    namespaceSelector:
      matchLabels:
        imgsign-enforce: ecdsa
    rules:
      - apiGroups: [""]
        apiVersions: [v1]
        operations: [CREATE, UPDATE]
        resources: [pods]
        scope: Namespaced
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingWebhookConfiguration
metadata:
  name: ${service_k2}
webhooks:
  - name: mldsa65.imgsign.security.example
    admissionReviewVersions: [v1]
    sideEffects: None
    failurePolicy: Fail
    timeoutSeconds: ${VERIFIER_TIMEOUT_SECONDS}
    clientConfig:
      service:
        name: ${service_k2}
        namespace: ${VERIFIER_NAMESPACE}
        path: /validate
        port: 443
      caBundle: ${ca_bundle}
    namespaceSelector:
      matchLabels:
        imgsign-enforce: mldsa65
    rules:
      - apiGroups: [""]
        apiVersions: [v1]
        operations: [CREATE, UPDATE]
        resources: [pods]
        scope: Namespaced
EOF

if ! kubectl apply --dry-run=client -f "$tmp_dir/resources.yaml" >/dev/null; then
  printf 'Manifest hasil render (baris awal):\n' >&2
  nl -ba "$tmp_dir/resources.yaml" | sed -n '1,50p' >&2
  die "Validasi manifest verifier gagal sebelum apply"
fi
kubectl apply -f "$tmp_dir/resources.yaml"
kubectl -n "$VERIFIER_NAMESPACE" rollout status "deployment/$service_k1"
kubectl -n "$VERIFIER_NAMESPACE" rollout status "deployment/$service_k2"
printf 'Eksperimen siap: %s (K0), %s (K1), %s (K2); verifier di namespace %s.\n' \
  "$NS_K0" "$NS_K1" "$NS_K2" "$VERIFIER_NAMESPACE"
