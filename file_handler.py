import csv
import json
 
from pathlib import Path
 
 
def load_config(config_path):
 
    with open(config_path, "r", encoding="utf-8") as file:
 
        return json.load(file)
 
 
def read_urls(input_file, url_column):
 
    with open(
        input_file,
        "r",
        encoding="utf-8-sig"
    ) as file:
 
        reader = csv.DictReader(file)
 
        if url_column not in (reader.fieldnames or []):
 
            raise ValueError(
                f"Missing column: {url_column}"
            )
 
        for row in reader:
 
            url = (row.get(url_column) or "").strip()
 
            if url:
                yield url
 
 
def open_jsonl(output_file, mode="a"):
 
    path = Path(output_file)
 
    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )
 
    return path.open(
        mode,
        encoding="utf-8"
    )
 
 
def write_jsonl(record, file):
 
    json_line = json.dumps(
        record,
        ensure_ascii=False
    )
 
    file.write(json_line + "\n")
 
    file.flush()