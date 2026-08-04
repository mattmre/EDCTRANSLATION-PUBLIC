{{- define "edc-translation.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "edc-translation.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name (include "edc-translation.name" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "edc-translation.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (include "edc-translation.fullname" .) .Values.serviceAccount.name -}}
{{- else -}}
{{- default "default" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}

{{- define "edc-translation.selectorLabels" -}}
app.kubernetes.io/name: {{ include "edc-translation.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "edc-translation.componentSelectorLabels" -}}
{{ include "edc-translation.selectorLabels" .root }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{- define "edc-translation.labels" -}}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version | replace "+" "_" }}
{{ include "edc-translation.selectorLabels" . }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: edc-translation
{{- end -}}

{{- define "edc-translation.componentLabels" -}}
{{ include "edc-translation.labels" .root }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{- define "edc-translation.image" -}}
{{- if .Values.image.digest -}}
{{- printf "%s@%s" .Values.image.repository .Values.image.digest -}}
{{- else -}}
{{- printf "%s:%s" .Values.image.repository .Values.image.tag -}}
{{- end -}}
{{- end -}}

{{- define "edc-translation.supplyChainAnnotations" -}}
{{- with .Values.image.digest }}
edc-translation.io/image-digest: {{ . | quote }}
{{- end }}
{{- with .Values.image.supplyChain.sbomRef }}
edc-translation.io/sbom-ref: {{ . | quote }}
{{- end }}
{{- with .Values.image.supplyChain.sbomSha256 }}
edc-translation.io/sbom-sha256: {{ . | quote }}
{{- end }}
{{- with .Values.image.supplyChain.signatureRef }}
edc-translation.io/signature-ref: {{ . | quote }}
{{- end }}
{{- with .Values.image.supplyChain.signatureSha256 }}
edc-translation.io/signature-sha256: {{ . | quote }}
{{- end }}
{{- with .Values.image.supplyChain.vulnerabilityScanRef }}
edc-translation.io/vulnerability-scan-ref: {{ . | quote }}
{{- end }}
{{- with .Values.image.supplyChain.vulnerabilityScanSha256 }}
edc-translation.io/vulnerability-scan-sha256: {{ . | quote }}
{{- end }}
{{- with .Values.image.supplyChain.buildProvenanceRef }}
edc-translation.io/build-provenance-ref: {{ . | quote }}
{{- end }}
{{- end -}}

{{/* Drain-safe pod settings for long-running translation work. */}}
{{- define "edc-translation.drainPodSpec" -}}
{{- if .Values.drain.enabled }}
terminationGracePeriodSeconds: {{ required "drain.terminationGracePeriodSeconds is required when drain.enabled=true" .Values.drain.terminationGracePeriodSeconds }}
{{- end }}
{{- end -}}

{{- define "edc-translation.drainLifecycle" -}}
{{- if .Values.drain.enabled }}
lifecycle:
  preStop:
    exec:
      # Shell-free Chainguard runtime: use Python for the preStop delay.
      command:
        - python
        - -c
        - import time; time.sleep({{ .Values.drain.preStopSleepSeconds | default 15 }})
{{- end }}
{{- end -}}

{{- define "edc-translation.leaseTimeoutEnv" -}}
{{- if .Values.drain.enabled }}
- name: EDC_TRANSLATION_LEASE_TTL_SECONDS
  value: {{ .Values.drain.leaseTtlSeconds | default 900 | quote }}
- name: EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS
  value: {{ .Values.drain.leaseHeartbeatSeconds | default 300 | quote }}
- name: EDC_TRANSLATION_PROCESSING_DEADLINE_SECONDS
  value: {{ .Values.drain.processingDeadlineSeconds | default 900 | quote }}
- name: EDC_TRANSLATION_REAP_INTERVAL_SECONDS
  value: {{ .Values.drain.reapIntervalSeconds | default 30 | quote }}
{{- end }}
{{- end -}}

{{/* Model cache and CT2 paths shared by model-executing containers. */}}
{{- define "edc-translation.modelRuntimeEnv" -}}
{{- $hasCt2Models := or .Values.translation.ct2.localCt2OpusModelDir .Values.translation.ct2.localCt2NllbModelDir .Values.translation.ct2.localCt2MadladModelDir -}}
{{- if and $hasCt2Models (not .Values.modelCache.enabled) -}}
{{- fail "modelCache.enabled=true is required when a local CT2 model directory is configured" -}}
{{- end -}}
{{- if and $hasCt2Models (not .Values.modelTrust.enabled) -}}
{{- fail "modelTrust.enabled=true is required when a local CT2 model directory is configured" -}}
{{- end -}}
{{- if .Values.modelCache.enabled }}
- name: EDC_TRANSLATION_MODEL_CACHE_REQUIRED
  value: "true"
- name: EDC_TRANSLATION_MODEL_CACHE_DIR
  value: {{ .Values.modelCache.mountPath | quote }}
{{- end }}
{{- if .Values.modelTrust.enabled }}
- name: EDC_TRANSLATION_MODEL_TRUST_MANIFEST
  value: {{ printf "%s/%s" (trimSuffix "/" (required "modelTrust.mountPath is required when modelTrust.enabled=true" .Values.modelTrust.mountPath)) (required "modelTrust.manifestKey is required when modelTrust.enabled=true" .Values.modelTrust.manifestKey) | quote }}
- name: EDC_TRANSLATION_MODEL_TRUST_MANIFEST_SHA256
  valueFrom:
    secretKeyRef:
      name: {{ required "modelTrust.existingSecret is required when modelTrust.enabled=true" .Values.modelTrust.existingSecret | quote }}
      key: {{ required "modelTrust.digestKey is required when modelTrust.enabled=true" .Values.modelTrust.digestKey | quote }}
{{- end }}
{{- with .Values.translation.ct2.localCt2OpusModelDir }}
- name: EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR
  value: {{ . | quote }}
{{- end }}
{{- with .Values.translation.ct2.localCt2NllbModelDir }}
- name: EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR
  value: {{ . | quote }}
{{- end }}
{{- with .Values.translation.ct2.localCt2MadladModelDir }}
- name: EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR
  value: {{ . | quote }}
{{- end }}
{{- end -}}

{{/* Trust-manifest Secret shared by every model-executing container. */}}
{{- define "edc-translation.modelTrustVolumeMount" -}}
{{- if .Values.modelTrust.enabled }}
- name: model-trust
  mountPath: {{ required "modelTrust.mountPath is required when modelTrust.enabled=true" .Values.modelTrust.mountPath | quote }}
  readOnly: true
{{- end }}
{{- end -}}

{{- define "edc-translation.modelTrustVolume" -}}
{{- if .Values.modelTrust.enabled }}
- name: model-trust
  secret:
    secretName: {{ required "modelTrust.existingSecret is required when modelTrust.enabled=true" .Values.modelTrust.existingSecret | quote }}
{{- end }}
{{- end -}}

{{/*
Local LLM env vars (for local_openai_compat provider) injected into containers
that perform live model calls (worker, mcp-http, main API).
*/}}
{{- define "edc-translation.localLlmEnv" -}}
{{- if .Values.localLlm.enabled }}
- name: EDC_TRANSLATION_LIVE_SMOKE
  value: "1"
- name: EDC_TRANSLATION_LOCAL_LLM_BASE_URL
  value: {{ required "localLlm.baseUrl is required when localLlm.enabled=true" .Values.localLlm.baseUrl | quote }}
- name: EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS
  value: {{ required "localLlm.modelIds with exact provider model IDs is required when localLlm.enabled=true" .Values.localLlm.modelIds | quote }}
{{- if .Values.localLlm.apiKey.existingSecret }}
- name: EDC_TRANSLATION_LOCAL_LLM_API_KEY
  valueFrom:
    secretKeyRef:
      name: {{ .Values.localLlm.apiKey.existingSecret | quote }}
      key: {{ required "localLlm.apiKey.key is required when localLlm.apiKey.existingSecret is set" .Values.localLlm.apiKey.key | quote }}
{{- end }}
{{- end }}
{{- end -}}

{{/*
Operator-tunable flood/size limits for API + MCP (process-local).
Defaults match product code; raise for trusted bulk ingest / agent farms.
*/}}
{{- define "edc-translation.rateLimitEnv" -}}
{{- with .Values.rateLimits }}
{{- if .submit }}
- name: EDC_TRANSLATION_SUBMIT_RATE_PER_SOURCE
  value: {{ .submit.perSource | default 60 | quote }}
- name: EDC_TRANSLATION_SUBMIT_RATE_GLOBAL
  value: {{ .submit.global | default 240 | quote }}
- name: EDC_TRANSLATION_SUBMIT_RATE_CONCURRENT
  value: {{ .submit.concurrent | default 32 | quote }}
- name: EDC_TRANSLATION_SUBMIT_RATE_WINDOW_SECONDS
  value: {{ .submit.windowSeconds | default 60 | quote }}
{{- end }}
{{- if .request }}
- name: EDC_TRANSLATION_MAX_BODY_BYTES
  value: {{ .request.maxBodyBytes | default 1048576 | quote }}
- name: EDC_TRANSLATION_MAX_CONCURRENT_REQUESTS
  value: {{ .request.maxConcurrentRequests | default 64 | quote }}
- name: EDC_TRANSLATION_BODY_READ_TIMEOUT_SECONDS
  value: {{ .request.bodyReadTimeoutSeconds | default 30 | quote }}
{{- end }}
{{- if .authAttempt }}
- name: EDC_AUTH_ATTEMPT_RATE_PER_SOURCE
  value: {{ .authAttempt.perSource | default 20 | quote }}
- name: EDC_AUTH_ATTEMPT_RATE_GLOBAL
  value: {{ .authAttempt.global | default 100 | quote }}
- name: EDC_AUTH_ATTEMPT_RATE_CONCURRENT
  value: {{ .authAttempt.concurrent | default 32 | quote }}
- name: EDC_AUTH_ATTEMPT_RATE_WINDOW_SECONDS
  value: {{ .authAttempt.windowSeconds | default 60 | quote }}
{{- end }}
{{- if .sessionLogin }}
- name: EDC_SESSION_LOGIN_RATE_PER_SOURCE
  value: {{ .sessionLogin.perSource | default 5 | quote }}
- name: EDC_SESSION_LOGIN_RATE_GLOBAL
  value: {{ .sessionLogin.global | default 20 | quote }}
- name: EDC_SESSION_LOGIN_RATE_CONCURRENT
  value: {{ .sessionLogin.concurrent | default 2 | quote }}
- name: EDC_SESSION_LOGIN_RATE_WINDOW_SECONDS
  value: {{ .sessionLogin.windowSeconds | default 60 | quote }}
{{- end }}
{{- if .mcp }}
- name: EDC_MCP_TOOL_RATE_WINDOW_SECONDS
  value: {{ .mcp.windowSeconds | default 60 | quote }}
- name: EDC_MCP_TOOL_ATTEMPT_RATE_PER_SOURCE
  value: {{ .mcp.attemptPerSource | default 60 | quote }}
- name: EDC_MCP_TOOL_ATTEMPT_RATE_GLOBAL
  value: {{ .mcp.attemptGlobal | default 240 | quote }}
- name: EDC_MCP_TOOL_ATTEMPT_RATE_CONCURRENT
  value: {{ .mcp.attemptConcurrent | default 32 | quote }}
- name: EDC_MCP_TOOL_EXEC_RATE_PER_SOURCE
  value: {{ .mcp.execPerSource | default 30 | quote }}
- name: EDC_MCP_TOOL_EXEC_RATE_GLOBAL
  value: {{ .mcp.execGlobal | default 120 | quote }}
- name: EDC_MCP_TOOL_TIMEOUT_SECONDS
  value: {{ .mcp.toolTimeoutSeconds | default 30 | quote }}
- name: EDC_MCP_TOOL_WORKERS
  value: {{ .mcp.toolWorkers | default 8 | quote }}
- name: EDC_MCP_AUDIT_WORKERS
  value: {{ .mcp.auditWorkers | default 4 | quote }}
- name: EDC_MCP_AUDIT_TIMEOUT_SECONDS
  value: {{ .mcp.auditTimeoutSeconds | default 2 | quote }}
{{- end }}
{{- end }}
{{- end -}}

{{/*
Host access (hostAliases) injected into pod specs for pods that need to reach
host-bound services such as the external model at host.docker.internal:8081.
The hostIP must be a literal IP reachable from the pod to the host's port 8081.
*/}}
{{- define "edc-translation.hostAliases" -}}
{{- if and .Values.hostAccess.enabled .Values.hostAccess.hostIP }}
hostAliases:
  - ip: {{ .Values.hostAccess.hostIP | quote }}
    hostnames:
{{- range .Values.hostAccess.hostnames }}
      - {{ . | quote }}
{{- end }}
{{- end }}
{{- end -}}
