#!/usr/bin/env python3
"""Receive a planned GitHub Artifact into the local client workspace."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
import zipfile


def expected_artifact(plan, artifact_id):
    identities = {(art["size_bytes"], art["sha256"])
                  for entry in plan["packages"]
                  if entry["mode"] in ("package_artifact", "volume_artifacts")
                  for art in entry["artifacts"] if art["id"] == artifact_id}
    if type(artifact_id) is not int or artifact_id < 1 or len(identities) != 1:
        raise ValueError("Artifact ID missing or inconsistent in the current plan")
    size, digest = identities.pop()
    if type(size) is not int or size <= 0 or not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("invalid Artifact size or SHA-256 in the current plan")
    return size, digest


def https_url(url):
    try:
        parsed = urlsplit(url)
        if not isinstance(url, str) or not parsed.netloc or any(ord(ch) < 32 for ch in url):
            raise ValueError
        if parsed.scheme == "https" and parsed.hostname and parsed.username is None and parsed.password is None:
            return url
    except (TypeError, ValueError):
        pass
    raise ValueError("invalid HTTPS download reference")


class HTTPSRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, https_url(newurl))


def connector_url(response, artifact_id):
    result = response.get("structuredContent", response)
    if "artifact_id" not in result:
        result = result.get("result", result)
    if type(result.get("artifact_id")) is not int or result["artifact_id"] != artifact_id:
        raise ValueError("connector Artifact ID does not match the requested ID")
    return https_url(result["file_uri"]["download_url"])


def open_download(url):
    # Do not attach credentials. The signed URL already authorizes this particular archive.
    return build_opener(HTTPSRedirect()).open(url, timeout=60)


def receive(plan, artifact_id, downloads, *, response=None, mounted=None):
    if (response is None) == (mounted is None):
        raise ValueError("supply a connector response or a mounted file")
    size, digest = expected_artifact(plan, artifact_id)
    url = connector_url(response, artifact_id) if response is not None else None
    downloads.mkdir(parents=True, exist_ok=True)
    target = downloads / f"{artifact_id}.zip"
    receipt = {"artifact_id": artifact_id, "archive": str(target), "bytes": size, "sha256": digest}
    if not target.is_symlink() and target.is_file() and target.stat().st_size == size:
        with target.open("rb") as prior:
            if hashlib.file_digest(prior, "sha256").hexdigest() == digest and zipfile.is_zipfile(target):
                return {**receipt, "reused": True}
    with tempfile.TemporaryDirectory(dir=downloads, prefix=".artifact-receive-") as scratch:
        partial = Path(scratch) / "archive.part"
        fingerprint = hashlib.sha256()
        count = 0
        try:
            with (open_download(url) if url is not None else Path(mounted).open("rb")) as source, partial.open("xb") as out:
                while chunk := source.read(min(1024 * 1024, size - count + 1)):
                    count += len(chunk)
                    if count > size:
                        break  # Read at most one extra byte and leave the target untouched.
                    out.write(chunk)
                    fingerprint.update(chunk)
        except HTTPError as exc:
            raise ValueError(f"Artifact download returned HTTP {exc.code}") from None
        except (OSError, http.client.HTTPException, ValueError) as exc:
            # Exceptions from HTTP clients may contain the opaque signed URL.
            raise ValueError(f"Artifact read/write failed ({type(exc).__name__})") from None
        if count != size or fingerprint.hexdigest() != digest:
            raise ValueError("Artifact length or SHA-256 mismatch")
        if not zipfile.is_zipfile(partial):
            raise ValueError("Artifact is not a ZIP archive")
        os.replace(partial, target)
    return {**receipt, "reused": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--artifact", type=int, required=True)
    parser.add_argument("--downloads", type=Path, required=True)
    parser.add_argument("--mounted", type=Path, help="local mounted ZIP; otherwise read connector JSON from stdin")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    response = None if args.mounted is not None else json.load(sys.stdin)
    result = receive(plan, args.artifact, args.downloads, response=response, mounted=args.mounted)
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
        sys.exit("invalid Artifact plan or connector response")
    except ValueError as exc:
        sys.exit(str(exc))
    except OSError as exc:
        sys.exit(f"Artifact workspace operation failed ({type(exc).__name__})")
