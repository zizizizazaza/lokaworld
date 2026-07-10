#!/usr/bin/env bash
# Smoke test for the population / survey subsystem.
#
#   usage:  bash backend/scripts/smoke_survey.sh [BASE_URL]
#           BASE_URL defaults to $LOKA_BASE or http://localhost:5001
#
# Steps 1–3 work WITHOUT an LLM key (scoping/analyze falls back to defaults,
# scoping/build is template-based, population/build is L1-only).
# Steps 4–5 (survey) need LLM_API_KEY set on the backend.

set -uo pipefail
BASE="${1:-${LOKA_BASE:-http://localhost:5001}}"
CT='Content-Type: application/json'

step() { printf '\n\033[1;36m== %s ==\033[0m\n' "$1"; }
post() { curl -s -X POST "$BASE$1" -H "$CT" -d "$2"; }
pretty() { python3 -m json.tool 2>/dev/null || cat; }

echo "backend = $BASE"

step "1) scoping/analyze  (no key needed)"
post /api/scoping/analyze '{"topic":"美国大选选情"}' | pretty

step "2) scoping/build — government angle  (template, no key)"
post /api/scoping/build '{"topic":"对某国征收碳税","angle":"government"}' | pretty

step "3) population/build — L1 (no key)"
post /api/population/build \
  '{"marginals":{"age":{"18-24":0.5,"65+":0.5},"gender":{"male":0.5,"female":0.5}},"size":200,"population_id":"smoke"}' \
  | pretty

step "4) survey/run  (★ needs LLM_API_KEY on the backend)"
RUN=$(post /api/survey/run \
  '{"population_id":"smoke","questions":[{"qid":"q1","type":"single_choice","text":"你支持这项政策吗？","options":["支持","中立","反对"]}]}')
echo "$RUN" | pretty
SID=$(echo "$RUN" | python3 -c "import sys,json; print((json.load(sys.stdin).get('data') or {}).get('survey_id',''))" 2>/dev/null || echo "")

if [ -n "$SID" ]; then
  step "5) survey/$SID/results  (weighted distribution)"
  curl -s "$BASE/api/survey/$SID/results" | pretty
  echo -e "\n\033[1;32m✅ smoke test finished — survey path works end-to-end\033[0m"
else
  echo -e "\n\033[1;33m⚠️  no survey_id from step 4 — is LLM_API_KEY set on the backend?\033[0m"
  exit 1
fi
