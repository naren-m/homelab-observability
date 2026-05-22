# Kustomize Component: homelab-observability

Wires any app's Deployment/StatefulSet with consistent observability env vars and Prometheus scrape annotations.

## Usage

### 1. Apps must declare `env: []` on container[0]

The component uses JSON6902 patches to append HOMELAB_* env vars. JSON6902
`add /env/-` requires the `env` array to already exist. Apps with a
container that has no env vars must include an empty list:

```yaml
spec:
  template:
    spec:
      containers:
        - name: myapp
          image: ...
          env: []          # required, can be empty
```

### 2. Each opted-in Deployment must carry `homelab.observability/enabled: "true"`

As of v0.1.1 the component is **opt-in per workload** via a label selector.
Set the label only on the Deployment(s) you want patched. Apps with both
backend and frontend Deployments would typically opt in only the backend.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: myapp-backend
  labels:
    homelab.observability/enabled: "true"   # opt this Deployment in
spec:
  template:
    metadata:
      labels:
        homelab.observability/enabled: "true"   # also on pod template
```

### 3. Reference the component in your kustomization.yaml

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization

resources:
  - deployment.yaml
  - service.yaml

components:
  - https://github.com/naren-m/homelab-observability//kustomize/component?ref=v0.1.1

labels:
  - includeSelectors: false
    pairs:
      app.kubernetes.io/name: myapp
      homelab.observability/service: myapp   # → OTEL_SERVICE_NAME (downward API)
```

### 4. Multi-container caveat

The component patches `containers[0]` only. Apps with sidecars must add an
override patch in their own kustomization to inject env vars into other
container indexes.

## What it sets

| Env var | Value |
|---|---|
| `HOMELAB_OTLP_ENDPOINT` | `http://tempo.monitoring.svc.cluster.local:4317` |
| `HOMELAB_LOKI_ENDPOINT` | `http://loki.monitoring.svc.cluster.local:3100/loki/api/v1/push` |
| `HOMELAB_SAMPLE_RATE` | `0.1` |
| `HOMELAB_ENV` | `prod` |
| `OTEL_SERVICE_NAME` | from `homelab.observability/service` pod label |

| Annotation | Value |
|---|---|
| `prometheus.io/scrape` | `"true"` |
| `prometheus.io/path` | `"/metrics"` |
| `prometheus.io/port` | `"5000"` (override per app if needed) |

## Override the OTLP endpoint or sampler

Apply a follow-up patch in your app's `kustomization.yaml`:

```yaml
patches:
  - target:
      kind: Deployment
      name: myapp
    patch: |-
      - op: replace
        path: /spec/template/spec/containers/0/env/0
        value:
          name: HOMELAB_SAMPLE_RATE
          value: "1.0"
```
