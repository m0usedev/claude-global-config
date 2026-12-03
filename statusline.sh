#!/bin/bash
# Statusline para Copilot CLI:
# modelo | effort | % contexto | % cuota | tiempo hasta reset
#
# Copilot pasa el estado de la sesión como JSON por stdin. Su esquema no está documentado en `copilot help config`,
# así que cada dato se busca en varios nombres posibles y se muestra "--" si no aparece.
# Para ver el JSON real: COPILOT_STATUSLINE_DEBUG=1 copilot, y se guarda en ~/.copilot/statusline-input.json

input=$(cat)

if [ -n "$COPILOT_STATUSLINE_DEBUG" ]; then
    printf '%s\n' "$input" > "$HOME/.copilot/statusline-input.json"
fi

field() {
    echo "$input" | jq -r "$1 // empty" 2>/dev/null
}

MODEL=$(field 'if (.model | type) == "string" then .model else (.model.display_name // .model.displayName // .model.name // .model.id) end')
EFFORT=$(field '.effort.level // .effortLevel // .reasoningEffort // .reasoning_effort // .model.effort // .model.reasoningEffort')
CTX_PCT=$(field '.context_window.used_percentage // .contextWindow.usedPercentage // .context.usedPercentage // .context.used_percentage')
QUOTA_PCT=$(field '.rate_limits.five_hour.used_percentage // .quota.usedPercentage // .quota.used_percentage // .usage.quotaPercentage')
RESETS_AT=$(field '.rate_limits.five_hour.resets_at // .quota.resetsAt // .quota.resets_at')

fmt_pct() {
    # LC_NUMERIC=C: con un locale como es_ES, printf espera coma decimal y falla con 12.6
    if [ -n "$1" ] && LC_NUMERIC=C printf '%.0f' "$1" >/dev/null 2>&1; then LC_NUMERIC=C printf '%.0f%%' "$1"; else echo "--"; fi
}

RESET_FMT="--"
if [ -n "$RESETS_AT" ]; then
    # Acepta segundos epoch o una fecha ISO
    if [[ "$RESETS_AT" =~ ^[0-9]+$ ]]; then RESET_EPOCH=$RESETS_AT; else RESET_EPOCH=$(date -d "$RESETS_AT" +%s 2>/dev/null); fi
    if [ -n "$RESET_EPOCH" ]; then
        DIFF=$((RESET_EPOCH - $(date +%s)))
        if [ "$DIFF" -gt 0 ]; then
            RESET_FMT="$((DIFF / 3600))h $(((DIFF % 3600) / 60))m"
        else
            RESET_FMT="reiniciando..."
        fi
    fi
fi

echo "[${MODEL:---}] | ⚡ effort: ${EFFORT:---} | 📊 ctx: $(fmt_pct "$CTX_PCT") | 🎯 cuota: $(fmt_pct "$QUOTA_PCT") | ⏳ reset en: ${RESET_FMT}"
