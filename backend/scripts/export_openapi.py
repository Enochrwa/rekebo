"""Write the OpenAPI contract to backend/openapi/openapi.json (committed; diffed in CI)."""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("APP_ENV", "test")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import create_app

out = Path(__file__).resolve().parents[1] / "openapi" / "openapi.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n")
print(f"wrote {out}")
