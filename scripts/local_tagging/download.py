"""Download the verified model files through direct HTTPS connections."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from urllib.parse import urlsplit


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base", default="https://huggingface.co",
                        help="Use an HTTPS Hugging Face mirror when needed")
    args = parser.parse_args()
    origin = urlsplit(args.base)
    if origin.scheme != "https" or not origin.hostname or origin.username or origin.query or origin.fragment:
        parser.error("Use an HTTPS model source URL")
    models = json.loads(Path(__file__).with_name("models-lock.json").read_text())
    for name, config in models.items():
        root = args.output / name
        root.mkdir(parents=True, exist_ok=True)
        for file in config["files"]:
            path = root / Path(file["path"]).name
            if path.exists():
                if digest(path) != file["sha256"]:
                    raise SystemExit(f"Existing {name}/{path.name} failed SHA-256 verification")
            else:
                partial = path.with_suffix(path.suffix + ".part")
                url = f"{args.base.rstrip('/')}/{config['repo']}/resolve/{config['revision']}/{file['path']}"
                if not partial.exists() or digest(partial) != file["sha256"]:
                    subprocess.run(
                        ["curl", "-fL", "--noproxy", "*", "--proto", "=https", "--proto-redir", "=https",
                         "--retry", "3", "--connect-timeout", "20", "-C", "-", "-o", str(partial), url],
                        check=True,
                    )
                if digest(partial) != file["sha256"]:
                    raise SystemExit(f"Downloaded {name}/{path.name} failed SHA-256 verification")
                partial.rename(path)
            print(f"{name}/{path.name} verified", flush=True)


if __name__ == "__main__":
    main()
