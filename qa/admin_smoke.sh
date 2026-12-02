#!/bin/sh
# Renders the admin dashboard offline in every owner state and checks the landmarks.
# Usage (php:8.2-cli image): sh qa/admin_smoke.sh <plugin-dir>
set -e
P="${1:-plugin/thesis-ai-bridge}"
D="$(dirname "$0")"
check() { state="$1"; shift; out="$(php "$D/admin_preview.php" "$P" "$state")"
  echo "$out" | grep -q "Fatal error\|Warning:" && { echo "FAIL $state: PHP error"; exit 1; }
  for needle in "$@"; do echo "$out" | grep -q -- "$needle" || { echo "FAIL $state: missing $needle"; exit 1; }; done
  echo "PASS $state"; }
check fresh 'data-mode="onboard"' 'Адреса AI-сервісу' 'is-current' 'Технічні деталі'
check create 'data-mode="create"' 'data-prompt-example' 'data-mood' 'Як це працює' 'thesis-ai-build-form'
check running 'data-mode="running"' 'thesis-ai-progress-bar' 'thesis-ai-events' 'Як працюють'
check done 'data-mode="ready"' 'Стиль сайту:' 'Редакційна розкіш' 'Опублікувати сайт' 'thesis_ai_publish_build' 'thesis-ai-edits' 'Створити сайт заново'
