import json
 
from pathlib import Path
from datetime import datetime, timezone
 
 
def load_checkpoint(config):
 
    rules = config["checkpoint"]
 
    if not rules["enabled"]:
        return None
 
    path = Path(rules["file"])
 
    if not path.exists():
        return None
 
    with path.open("r", encoding="utf-8") as file:
 
        return json.load(file)
 
 
def save_checkpoint(
    config,
    saved_count,
    last_source,
    status="running"
):
 
    rules = config["checkpoint"]
 
    if not rules["enabled"]:
        return
 
    path = Path(rules["file"])
 
    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )
 
    progress = {
        "saved_count": saved_count,
        "last_source": last_source,
        "status": status,
        "updated_at": datetime.now(
            timezone.utc
        ).isoformat()
    }
 
    temp_path = path.with_suffix(
        path.suffix + ".tmp"
    )
 
    with temp_path.open(
        "w",
        encoding="utf-8"
    ) as file:
 
        json.dump(
            progress,
            file,
            indent=4,
            ensure_ascii=False
        )
 
    temp_path.replace(path)