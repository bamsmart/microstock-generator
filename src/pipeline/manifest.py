"""
State tracking and manifest manager for processed assets.
Keeps records of processed hashes, filenames, prompts, and metadata.
"""

import json
import hashlib
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime


def calculate_file_hash(file_path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


class ManifestManager:
    def __init__(self, manifest_file: Path):
        self.manifest_file = manifest_file
        self.data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if self.manifest_file.exists():
            try:
                with open(self.manifest_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"records": {}, "created_at": datetime.now().isoformat()}

    def save(self):
        self.manifest_file.parent.mkdir(parents=True, exist_ok=True)
        self.data["updated_at"] = datetime.now().isoformat()
        temp_file = self.manifest_file.with_suffix(".tmp")
        try:
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            temp_file.replace(self.manifest_file)
        except Exception:
            if temp_file.exists():
                temp_file.unlink(missing_ok=True)

    def is_processed(self, file_hash: str) -> bool:
        return file_hash in self.data.get("records", {})

    def is_uploaded(self, file_hash: str) -> bool:
        rec = self.data.get("records", {}).get(file_hash)
        return bool(rec and rec.get("uploaded_sftp") is True)

    def mark_uploaded(self, file_hash: str, filename: str, remote_host: str = "sftp.contributor.adobestock.com"):
        records = self.data.setdefault("records", {})
        rec = records.setdefault(file_hash, {"output_name": filename})
        rec["uploaded_sftp"] = True
        rec["uploaded_at"] = datetime.now().isoformat()
        rec["uploaded_host"] = remote_host
        self.save()

    def get_record_by_output_name(self, output_name: str) -> Optional[Dict[str, Any]]:
        """Return the manifest record matching output_name, or None if not found."""
        for rec in self.data.get("records", {}).values():
            if rec.get("output_name") == output_name and not rec.get("manually_removed"):
                return rec
        return None

    def mark_raw_removed(self, raw_hash: str, original_name: str, output_name: str):
        """Record that an asset was manually deleted so retries do not re-process it."""
        key = f"removed:{raw_hash or original_name}"
        self.data.setdefault("records", {})[key] = {
            "original_name": original_name,
            "raw_hash": raw_hash,
            "output_name": output_name,
            "manually_removed": True,
            "timestamp": datetime.now().isoformat(),
        }
        self.save()

    def is_raw_already_processed(self, raw_hash: str, raw_stem: str, result_folder: Path) -> Optional[str]:
        """
        Return existing output filename if this raw asset (by raw_hash or original_name)
        was already processed AND its output file still exists in result_folder,
        or was intentionally removed by the user.
        """
        for rec in self.data.get("records", {}).values():
            out_name = rec.get("output_name", "")
            if (raw_hash and rec.get("raw_hash") == raw_hash) or rec.get("original_name") == raw_stem:
                if rec.get("manually_removed") is True:
                    return f"{out_name or raw_stem} (manually removed)"
                if out_name and (result_folder / out_name).exists():
                    return out_name
        return None

    def record_asset(
        self,
        file_hash: str,
        original_name: str,
        output_name: str,
        asset_type: str,
        dimensions: tuple,
        megapixels: float,
        file_size_mb: float,
        prompt: Optional[str] = None,
        title: Optional[str] = None,
        keywords: Optional[list] = None,
        category_id: Optional[int] = None,
        raw_hash: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ):
        rec: Dict[str, Any] = {
            "original_name": original_name,
            "raw_hash": raw_hash or "",
            "output_name": output_name,
            "asset_type": asset_type,
            "dimensions": f"{dimensions[0]}x{dimensions[1]}",
            "megapixels": round(megapixels, 2),
            "file_size_mb": round(file_size_mb, 2),
            "prompt": prompt or "",
            "title": title or "",
            "keywords": keywords or [],
            "category_id": category_id or 8,
            "timestamp": datetime.now().isoformat()
        }
        if extra:
            for k, v in extra.items():
                if v is not None:
                    rec[k] = v
        self.data.setdefault("records", {})[file_hash] = rec
        self.save()

