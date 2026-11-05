"""Generates ../openapi.yaml and ../openapi.json from the FastAPI source definitions.

Run from this folder:  python generate_openapi.py
"""

import json
from pathlib import Path

import yaml

from main import app

out_dir = Path(__file__).resolve().parent.parent
schema = app.openapi()
(out_dir / "openapi.json").write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(out_dir / "openapi.yaml").write_text(yaml.safe_dump(schema, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")
print(f"OpenAPI {schema['openapi']} - {len(schema['paths'])} paths written to {out_dir}")
