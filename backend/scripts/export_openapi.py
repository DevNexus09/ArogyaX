"""Write the API's OpenAPI document to frontend/src/api/openapi.json (the typed contract).

Run with `make api-gen`. CI re-runs it and fails if the committed file differs (contract drift).
Needs the usual required env vars (DATABASE_URL, JWT_SECRET, JOBS_SECRET) but no database.
"""

import json
from pathlib import Path

from app.main import create_app

OUT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "openapi.json"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    spec = create_app().openapi()
    OUT.write_text(
        json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
