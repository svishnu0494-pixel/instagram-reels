#!/usr/bin/env bash
# Starts FreeLLMAPI (github.com/tashfeenahmed/freellmapi, MIT) inside the GitHub job as the free backup
# script writer (after Gemini, before paid Claude Haiku). Same image the official install.sh uses, but
# pinned, bound to 127.0.0.1 only, and configured from secrets with its declarative startup config.
#
# Needs at least one of GROQ_API_KEY / CEREBRAS_API_KEY / OPENROUTER_API_KEY (GEMINI_API_KEY is added too).
# On success it writes FREELLMAPI_URL and FREELLMAPI_KEY to $GITHUB_ENV. Never fails the job: if anything
# goes wrong, the pipeline just keeps its old Gemini -> Claude order.
set -uo pipefail

IMAGE="ghcr.io/tashfeenahmed/freellmapi:v0.16.75"
PORT=3001

if [ -z "${GROQ_API_KEY:-}${CEREBRAS_API_KEY:-}${OPENROUTER_API_KEY:-}" ]; then
  echo "::notice title=FreeLLMAPI skipped::No Groq/Cerebras/OpenRouter key secret set, so Claude stays the backup."
  exit 0
fi

LOADED="$(for v in GROQ_API_KEY CEREBRAS_API_KEY OPENROUTER_API_KEY GEMINI_API_KEY; do [ -n "${!v:-}" ] && printf '%s ' "${v%%_API_KEY}"; done)"
ADMIN_PASS="$(openssl rand -hex 16)"
export ADMIN_PASS
CONFIG_JSON="$(python3 - <<'EOF'
import json, os
keys = [{"platform": p, "key": os.environ[v]} for p, v in
        [("groq", "GROQ_API_KEY"), ("cerebras", "CEREBRAS_API_KEY"),
         ("openrouter", "OPENROUTER_API_KEY"), ("google", "GEMINI_API_KEY")]
        if os.environ.get(v, "").strip()]
print(json.dumps({"admin": {"email": "ci@localhost.test", "password": os.environ["ADMIN_PASS"]}, "keys": keys}))
EOF
)"

if ! docker run -d --name freellmapi -p "127.0.0.1:${PORT}:3001" \
     -e NODE_ENV=production -e PORT=3001 -e FREELLMAPI_HOST_BIND=127.0.0.1 \
     -e ENCRYPTION_KEY="$(openssl rand -hex 32)" -e FREEAPI_CONFIG_JSON="$CONFIG_JSON" \
     "$IMAGE" >/dev/null; then
  echo "WARNING: FreeLLMAPI container did not start; Claude stays the backup."
  exit 0
fi

for _ in $(seq 1 45); do
  curl -fsS "http://127.0.0.1:${PORT}/api/ping" >/dev/null 2>&1 && break
  sleep 2
done

TOKEN="$(curl -fsS -X POST "http://127.0.0.1:${PORT}/api/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"ci@localhost.test\",\"password\":\"${ADMIN_PASS}\"}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])' 2>/dev/null)"
KEY="$(curl -fsS "http://127.0.0.1:${PORT}/api/settings/api-key" -H "Authorization: Bearer ${TOKEN}" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["apiKey"])' 2>/dev/null)"

if [ -z "$KEY" ]; then
  echo "WARNING: FreeLLMAPI started but its API key could not be read; Claude stays the backup."
  docker logs --tail 40 freellmapi 2>&1 | grep -v -i "key\|token\|password" || true
  exit 0
fi

echo "::add-mask::$KEY"
echo "FREELLMAPI_URL=http://127.0.0.1:${PORT}" >> "$GITHUB_ENV"
echo "FREELLMAPI_KEY=$KEY" >> "$GITHUB_ENV"
docker logs freellmapi 2>&1 | grep '\[config\]' || true

# One tiny request so every run shows (as a notice on the check) whether the free backup really answers.
SMOKE="$(curl -sS -m 90 -D /tmp/fl_headers -o /tmp/fl_body -w '%{http_code}' "http://127.0.0.1:${PORT}/v1/chat/completions" \
  -H "Authorization: Bearer ${KEY}" -H 'Content-Type: application/json' \
  -d '{"model":"auto:smart","messages":[{"role":"user","content":"Reply with the single word OK"}],"max_tokens":16}')"
VIA="$(grep -i '^x-routed-via:' /tmp/fl_headers | cut -d' ' -f2- | tr -d '\r')"
if [ "$SMOKE" = "200" ]; then
  echo "::notice title=FreeLLMAPI ready::Keys loaded: ${LOADED}. Test request answered via ${VIA:-unknown}"
else
  echo "::warning title=FreeLLMAPI test failed::Keys loaded: ${LOADED}. HTTP ${SMOKE}: $(head -c 300 /tmp/fl_body | tr -d '\n')"
fi
echo "FreeLLMAPI is running as the free script backup."
