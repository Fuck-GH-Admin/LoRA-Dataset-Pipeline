#!/usr/bin/env python3
"""Receive one cache-read job. Read one normalized read_output JSON object per stdin line."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile


def receive(plan, pid, job, downloads, lines, *, with_proof=False):
    entries = [e for e in plan["packages"] if e["package"]["package_id"] == pid and e["mode"] == "server_cache"]
    if len(entries) != 1:
        raise ValueError("expected exactly one cache package in the current plan")
    package = entries[0]["package"]
    size, digest = package["archive_size"], package["archive_sha256"]
    if type(size) is not int or not 0 < size < 10_000_000 or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("invalid cached archive identity")
    downloads.mkdir(parents=True, exist_ok=True)
    target = downloads / (digest + ".zip")
    if with_proof:
        challenge = entries[0]["cache_challenge"]
        if not re.fullmatch("[a-f0-9]{64}", challenge):
            raise ValueError("invalid worker cache challenge")
        proof = hashlib.sha256(bytes.fromhex(challenge))
    offset = 0
    with tempfile.TemporaryDirectory(dir=downloads, prefix=".cache-receive-") as scratch:
        partial = Path(scratch) / "archive.part"
        with partial.open("w+b") as out:
            for line in lines:
                chunk = json.loads(line)
                if (chunk["job_id"] != job or chunk["state"] != "finished" or chunk["stream"] != "stdout"
                        or chunk["encoding"] != "base64" or chunk["dropped_bytes"] != 0
                        or chunk["available_bytes"] != size):
                    raise ValueError("incomplete cache job or different output stream")
                data = base64.b64decode(chunk["data"], validate=True)
                start, end = chunk["offset"], chunk["next_offset"]
                if (type(start) is not int or type(end) is not int or not 0 <= start <= offset
                        or end != start + len(data) or end > size or chunk["eof"] is not (end == size)):
                    raise ValueError("invalid cache chunk offsets or end marker")
                if start == offset:
                    out.write(data)
                    if with_proof:
                        proof.update(data)
                    offset = end
                else:
                    out.seek(start)
                    if end > offset or out.read(len(data)) != data:
                        raise ValueError("conflicting replayed cache chunk")
                    out.seek(offset)
            out.seek(0)
            if offset != size or hashlib.file_digest(out, "sha256").hexdigest() != digest:
                raise ValueError("cache transfer is incomplete or has the wrong SHA-256")
        os.replace(partial, target)
    if with_proof:
        return {"package_id": pid, "archive": str(target), "bytes": size, "cache_proof": proof.hexdigest()}
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--job", required=True)
    parser.add_argument("--downloads", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    print(json.dumps(receive(plan, args.package, args.job, args.downloads, sys.stdin, with_proof=True)))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError) as exc:
        sys.exit(str(exc))
