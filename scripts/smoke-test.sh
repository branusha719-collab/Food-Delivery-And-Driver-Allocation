#!/usr/bin/env bash
# Checks a running stack from the outside, through Nginx. Run the seed first.
#   bash scripts/smoke-test.sh
set -euo pipefail
APP=${APP_URL:-http://localhost:8080}
DASH=${DASHBOARD_URL:-http://localhost:8081}

check() { # name, expected status, curl arguments
  local name=$1 want=$2 got; shift 2
  got=$(curl -s -o /dev/null -w '%{http_code}' "$@")
  if [ "$got" = "$want" ]; then echo "ok    $name"; else echo "FAIL  $name: got $got, wanted $want"; exit 1; fi
}

check "customer app"                    200 "$APP/"
check "customer deep link"              200 "$APP/profile/orders"
check "dashboard"                       200 "$DASH/admin"
check "ML routes need a login"           401 "$APP/api/ml/health"
check "orders need a login"             401 "$APP/api/orders"
check "wrong password is refused"       401 -X POST "$APP/api/auth/login" -H 'Content-Type: application/json' \
      -d '{"email":"nobody@example.com","password":"Wrong@12345"}'

curl -sf "$APP/restaurants/" | grep -q '"name"' && echo "ok    restaurants from database"
echo "All smoke tests passed."
