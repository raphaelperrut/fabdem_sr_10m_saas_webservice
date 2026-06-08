#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if [[ "${1:-}" == "--check" ]]; then
  test -f Dockerfile
  test -f docker-compose.yml
  test -f .env.example
  test -d src/dtm_sr
  test -f docs/model_cards/deepdem-fabdem-s2-v0.json
  echo "Local bootstrap files are present."
  exit 0
fi

cat <<'EOF'
DTM-SR local bootstrap

1. Copy environment defaults:
   cp .env.example .env

2. Start the full local stack with fake provider/fake model defaults:
   docker compose up --build

3. Check the API health endpoint:
   curl -fsS http://127.0.0.1:8000/api/v1/health

4. Open the frontend separately during UI development:
   cd frontend
   npm install
   npm run serve

5. Stop the local stack:
   docker compose down --remove-orphans

Real checkpoint smoke is manual. Place the file at:
   models/deepdem_model.ckpt

Then run:
   python scripts/check_model_checkpoint.py --path models/deepdem_model.ckpt --metadata docs/model_cards/deepdem-fabdem-s2-v0.json
EOF
