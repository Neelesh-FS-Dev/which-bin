"""Write the generated OpenAPI document to openapi/openapi.json, or check that the checked-in copy is current.

python -m app.openapi_export           # write
python -m app.openapi_export --check   # exit 1 if the checked-in file differs (CI)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app.config import REPO_ROOT, Settings
from app.main import create_app

TARGET = REPO_ROOT / "openapi" / "openapi.json"


def build_spec() -> dict:  # type: ignore[type-arg]
    settings = Settings(_env_file=None, app_env="test", off_contact="ci", device_hash_secret="ci-only")  # noqa: S106 - spec generation only
    return create_app(settings).openapi()


def render() -> str:
    return json.dumps(build_spec(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != text:
            print("openapi/openapi.json is out of date: run `python -m app.openapi_export`", file=sys.stderr)
            return 1
        print("openapi/openapi.json is up to date")
        return 0
    Path(TARGET).write_text(text, encoding="utf-8")
    print(f"wrote {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
