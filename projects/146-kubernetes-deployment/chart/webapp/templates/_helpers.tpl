{{/*
Named templates shared by every manifest. Kubernetes names are DNS labels,
so everything is truncated to 63 characters with no trailing dash.
*/}}

{{/* Chart name, optionally overridden. */}}
{{- define "webapp.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Fully qualified app name: "<release>-<chart>", or just "<release>" when the
release name already contains the chart name (avoids "webapp-webapp").
*/}}
{{- define "webapp.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/* "webapp-1.0.0", with "+" (illegal in labels) replaced. */}}
{{- define "webapp.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Selector labels. These are immutable on a Deployment, so they must never
include anything that changes between releases (like the chart version).
*/}}
{{- define "webapp.selectorLabels" -}}
app.kubernetes.io/name: {{ include "webapp.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/* Recommended labels applied to every object. */}}
{{- define "webapp.labels" -}}
helm.sh/chart: {{ include "webapp.chart" . }}
{{ include "webapp.selectorLabels" . }}
app.kubernetes.io/version: {{ .Values.image.tag | default .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "webapp.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "webapp.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{/* repository@digest when pinned, otherwise repository:tag. */}}
{{- define "webapp.image" -}}
{{- if .Values.image.digest }}
{{- printf "%s@%s" .Values.image.repository .Values.image.digest }}
{{- else }}
{{- printf "%s:%s" .Values.image.repository (.Values.image.tag | default .Chart.AppVersion | toString) }}
{{- end }}
{{- end }}

{{/* True ("true") when the chart itself renders a Secret. */}}
{{- define "webapp.createSecret" -}}
{{- if and (not .Values.secrets.existingSecret) .Values.secrets.data }}true{{ end }}
{{- end }}

{{/* Name of the Secret the pods read, or "" when there is none. */}}
{{- define "webapp.secretName" -}}
{{- if .Values.secrets.existingSecret }}
{{- .Values.secrets.existingSecret }}
{{- else if .Values.secrets.data }}
{{- include "webapp.fullname" . }}
{{- end }}
{{- end }}

{{/*
The smallest number of replicas that can exist. A PodDisruptionBudget on a
single replica would block every node drain, so the PDB is skipped then.
*/}}
{{- define "webapp.minReplicas" -}}
{{- if .Values.autoscaling.enabled }}{{ .Values.autoscaling.minReplicas }}{{ else }}{{ .Values.replicaCount }}{{ end }}
{{- end }}

{{/*
Cross-field validation that JSON Schema cannot express. Called from the
Deployment, so a bad combination fails the whole render with a clear message.
*/}}
{{- define "webapp.validate" -}}
{{- if .Values.autoscaling.enabled }}
{{- if gt (int .Values.autoscaling.minReplicas) (int .Values.autoscaling.maxReplicas) }}
{{- fail (printf "autoscaling.minReplicas (%d) must not exceed autoscaling.maxReplicas (%d)" (int .Values.autoscaling.minReplicas) (int .Values.autoscaling.maxReplicas)) }}
{{- end }}
{{- if and (not .Values.autoscaling.targetCPUUtilizationPercentage) (not .Values.autoscaling.targetMemoryUtilizationPercentage) }}
{{- fail "autoscaling.enabled needs targetCPUUtilizationPercentage or targetMemoryUtilizationPercentage" }}
{{- end }}
{{- if and .Values.autoscaling.targetCPUUtilizationPercentage (not .Values.resources.requests.cpu) }}
{{- fail "CPU autoscaling needs resources.requests.cpu: utilisation is measured against the request" }}
{{- end }}
{{- end }}
{{- if .Values.podDisruptionBudget.enabled }}
{{- $min := include "webapp.pdbValue" (dict "pdb" .Values.podDisruptionBudget "key" "minAvailable") }}
{{- $max := include "webapp.pdbValue" (dict "pdb" .Values.podDisruptionBudget "key" "maxUnavailable") }}
{{- if and (ne $min "") (ne $max "") }}
{{- fail "podDisruptionBudget: set only one of minAvailable or maxUnavailable" }}
{{- end }}
{{- if and (eq $min "") (eq $max "") }}
{{- fail "podDisruptionBudget: set minAvailable or maxUnavailable" }}
{{- end }}
{{- end }}
{{- if and .Values.ingress.enabled (not .Values.ingress.hosts) }}
{{- fail "ingress.enabled needs at least one entry in ingress.hosts" }}
{{- end }}
{{- end }}

{{/*
A PDB field as a string, "" when unset. 0 is a meaningful value here
("no voluntary disruptions"), so `default` cannot be used: it treats 0 as empty.
Usage: include "webapp.pdbValue" (dict "pdb" .Values.podDisruptionBudget "key" "minAvailable")
*/}}
{{- define "webapp.pdbValue" -}}
{{- if hasKey .pdb .key }}{{ index .pdb .key | toString }}{{ end }}
{{- end }}
