
import yaml
from pathlib import Path

openapi_dir = Path("openapi")

for file_path in openapi_dir.glob("*.yaml"):
    try:
        with open(file_path, "r", encoding="utf-8") as file:
            specification = yaml.safe_load(file)

        assert specification["openapi"] == "3.0.3"
        assert "info" in specification
        assert "paths" in specification

        print(f"[OK] {file_path.name}")

    except Exception as error:
        print(f"[ERROR] {file_path.name}: {error}")
