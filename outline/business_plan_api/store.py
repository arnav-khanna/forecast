"""Simple local persistence with atomic JSON record writes."""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional
from uuid import uuid4


class IntakeStore:
    """File-backed record store intended for local development and prototypes."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def create(self, intake: Mapping[str, Any], forecast_inputs: Mapping[str, Any]) -> Dict[str, Any]:
        now = _timestamp()
        record = {
            "id": str(uuid4()),
            "created_at": now,
            "updated_at": now,
            "intake": dict(intake),
            "forecast_inputs": dict(forecast_inputs),
        }
        self._write(record)
        return record

    def get(self, record_id: str) -> Optional[Dict[str, Any]]:
        path = self._path(record_id)
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def list(self) -> List[Dict[str, Any]]:
        records: List[Dict[str, Any]] = []
        for path in sorted(self.data_dir.glob("*.json"), reverse=True):
            record = json.loads(path.read_text(encoding="utf-8"))
            company = record["intake"]["company"]
            records.append({
                "id": record["id"],
                "created_at": record["created_at"],
                "updated_at": record["updated_at"],
                "entity_id": company["entity_id"],
                "legal_name": company["legal_name"],
            })
        return records

    def replace(self, record_id: str, intake: Mapping[str, Any], forecast_inputs: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        existing = self.get(record_id)
        if existing is None:
            return None
        existing["intake"] = dict(intake)
        existing["forecast_inputs"] = dict(forecast_inputs)
        existing["updated_at"] = _timestamp()
        self._write(existing)
        return existing

    def _path(self, record_id: str) -> Path:
        if not record_id or any(character not in "0123456789abcdef-" for character in record_id.lower()):
            raise ValueError("Invalid record id")
        return self.data_dir / "{}.json".format(record_id)

    def _write(self, record: Mapping[str, Any]) -> None:
        destination = self._path(str(record["id"]))
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=str(self.data_dir), delete=False) as temporary:
            json.dump(record, temporary, ensure_ascii=False, indent=2, sort_keys=True)
            temporary.write("\n")
            temporary_path = Path(temporary.name)
        os.replace(temporary_path, destination)


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
