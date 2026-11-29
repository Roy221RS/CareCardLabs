#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../backend"
.venv/bin/python -c 'import json; from app.main import app; print(json.dumps(app.openapi()))' > ../frontend/openapi.json
cd ../frontend
npx openapi-typescript openapi.json -o src/types.ts
