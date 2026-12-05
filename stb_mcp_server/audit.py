"""Audit log JSONL untuk setiap panggilan tool (argumen diredaksi)."""

import hashlib
import json
import os
import sys
import time
from typing import Any, Dict

from .policy import redact

_MAX_STR = 500
_ROTATE_AT = 10 * 1024 * 1024


class Audit:
    def __init__(self, path: str, host: str):
        self.host = host
        self.path = None if path.strip().lower() == "off" else os.path.expanduser(path)

    @staticmethod
    def _clean(args: Dict[str, Any]) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for k, v in args.items():
            if isinstance(v, str):
                if k == "content":
                    v = {"bytes": len(v.encode()), "sha256": hashlib.sha256(v.encode()).hexdigest()}
                else:
                    v = redact(v)
                    v = v if len(v) <= _MAX_STR else v[:_MAX_STR] + "…"
            out[k] = v
        return out

    def record(self, tool: str, args: Dict[str, Any], ok: bool, ms: int, size: int = 0, error: str = "") -> None:
        if not self.path:
            return
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "host": self.host,
            "tool": tool,
            "args": self._clean(args),
            "ok": ok,
            "ms": ms,
            "bytes_out": size,
        }
        if error:
            entry["error"] = redact(error)[:300]
        try:
            os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
            if os.path.exists(self.path) and os.path.getsize(self.path) > _ROTATE_AT:
                os.replace(self.path, self.path + ".1")
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as e:  # audit tidak boleh menjatuhkan tool
            print(f"[stb-mcp] audit log gagal: {e}", file=sys.stderr)
