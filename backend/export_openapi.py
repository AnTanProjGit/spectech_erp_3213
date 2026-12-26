import json
import sys
from pathlib import Path

from app.main import app


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
