#!/usr/bin/env bash
# render-dashboard.sh
# Render a Grafana dashboard template to a per-app ConfigMap.
#
# Usage:
#   ./scripts/render-dashboard.sh \
#       --template golden-signals \
#       --app ramayanam \
#       --namespace ramayanam \
#       --out base/applications/ramayanam/dashboard-cm.yaml
set -euo pipefail

template=""
app=""
namespace=""
out=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --template) template="$2"; shift 2 ;;
        --app) app="$2"; shift 2 ;;
        --namespace) namespace="$2"; shift 2 ;;
        --out) out="$2"; shift 2 ;;
        *) echo "unknown arg: $1" >&2; exit 1 ;;
    esac
done

[[ -z "$template" || -z "$app" || -z "$namespace" || -z "$out" ]] && {
    echo "missing required args. usage:" >&2
    echo "  $0 --template <name> --app <name> --namespace <ns> --out <path>" >&2
    exit 1
}

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tmpl="$script_dir/../dashboards/${template}.tmpl.json"

if [[ ! -f "$tmpl" ]]; then
    echo "template not found: $tmpl" >&2
    echo "available:" >&2
    ls "$script_dir/../dashboards/"*.tmpl.json >&2 || true
    exit 1
fi

# Render: substitute ${APP} and ${NAMESPACE}
rendered=$(APP="$app" NAMESPACE="$namespace" envsubst < "$tmpl")

cat > "$out" <<EOF
apiVersion: v1
kind: ConfigMap
metadata:
  name: ${app}-dashboard
  namespace: monitoring
  labels:
    grafana_dashboard: "1"
    homelab.observability/source-template: ${template}
data:
  ${app}-${template}.json: |
$(echo "$rendered" | sed 's/^/    /')
EOF

echo "rendered: $out"
