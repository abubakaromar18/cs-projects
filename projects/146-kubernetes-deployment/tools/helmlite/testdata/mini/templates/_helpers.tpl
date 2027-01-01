{{- define "mini.name" -}}{{ .Values.name | default "mini" | trunc 5 }}{{- end }}
