#!/usr/bin/env bash
# Usage: traffic.sh [error_ratio] [slow_ratio] [seconds]
error="${1:-0}"
slow="${2:-0}"
end=$((SECONDS + ${3:-600}))

while ((SECONDS < end)); do
  curl -s -o /dev/null "http://localhost:8010/demo?error=${error}&slow=${slow}" &
  sleep 0.2
done
wait
