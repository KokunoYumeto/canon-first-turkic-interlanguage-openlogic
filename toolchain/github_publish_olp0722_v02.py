#!/usr/bin/env python3
"""Publish the bounded OLP-0722 public tree and release assets, then verify anonymously."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE / "github_repo"
ARTIFACTS = HERE / "artifacts"
RECEIPTS = HERE / "publication_receipts"
FINAL = RECEIPTS / "GITHUB_PUBLICATION_RECEIPT.json"
OWNER = "KokunoYumeto"
NAME = "canon-first-turkic-interlanguage-openlogic"
FULL = f"{OWNER}/{NAME}"
URL = f"https://github.com/{FULL}"
TAG = "v2.0.0"
ASSET_NAMES = (
    "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-SOURCE-PROVENANCE.zip",
    "CANON-FIRST-INTERTURKIC-OPENLOGIC-OLP-0722-COMPLETE-DECISION-PROVENANCE.zip",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-LATN.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-CYRL.pdf",
    "OPEN-LOGIC-CANON-FIRST-INTERTURKIC-OLP-0722-ARAB.pdf",
    "PUBLICATION_ASSET_MANIFEST.json",
    "SHA256SUMS",
)


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(args: list[str], *, cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, cwd=cwd, text=True, encoding="utf-8", errors="replace", capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(args)}\n{result.stderr[-4000:]}")
    return result


def public_get(url: str, timeout: int = 900) -> tuple[bytes, str]:
    request = urllib.request.Request(url, headers={"User-Agent": "Codex-InterTurkic-OLP0722-public-readback"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(), response.geturl()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:2000]
        raise RuntimeError(f"anonymous GitHub HTTP {error.code}: {detail}") from None


def public_download(url: str, target: Path, timeout: int = 1800) -> tuple[int, str, str]:
    """Stream an anonymous public object to disk and return size/hash/final URL."""
    request = urllib.request.Request(url, headers={"User-Agent": "Codex-InterTurkic-OLP0722-public-readback"})
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, target.open("wb") as handle:
            final_url = response.geturl()
            while True:
                chunk = response.read(8 * 1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:2000]
        raise RuntimeError(f"anonymous GitHub HTTP {error.code}: {detail}") from None
    return size, digest.hexdigest(), final_url


def public_json(url: str) -> dict[str, Any]:
    raw, _ = public_get(url)
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError("anonymous GitHub response is not an object")
    return value


def local_repo_inventory() -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for path in sorted(item for item in REPO.rglob("*") if item.is_file() and ".git" not in item.parts):
        relative = path.relative_to(REPO).as_posix()
        raw = path.read_bytes()
        rows[relative] = {"bytes": len(raw), "sha256": sha256_bytes(raw)}
    if len(rows) < 2000:
        raise RuntimeError("public repository staging tree is implausibly small")
    return rows


def verify_local() -> None:
    required = [REPO / "README.md", REPO / "RELEASE_MANIFEST.json", REPO / "SHA256SUMS", REPO / ".gitattributes"]
    required.extend(ARTIFACTS / name for name in ASSET_NAMES)
    for path in required:
        if not path.is_file():
            raise RuntimeError(f"GitHub publication input missing: {path}")
    if (REPO / ".gitattributes").read_text(encoding="ascii") != "* -text\n":
        raise RuntimeError("Git exact-byte EOL protection is missing")


def ensure_repository() -> str:
    verify_local()
    run(["git", "init", "-b", "main"], cwd=REPO) if not (REPO / ".git").is_dir() else None
    run(["git", "config", "core.autocrlf", "false"], cwd=REPO)
    run(["git", "config", "user.name", "Open Interlanguage Project"], cwd=REPO)
    run(["git", "config", "user.email", "open-interlanguage-project@users.noreply.github.com"], cwd=REPO)
    run(["git", "add", "--", "."], cwd=REPO)
    changes = run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=REPO).stdout.strip()
    if changes:
        run(["git", "commit", "-m", "Publish complete 722-record Inter-Turkic reader edition"], cwd=REPO)
    commit = run(["git", "rev-parse", "HEAD"], cwd=REPO).stdout.strip()
    view = run(["gh", "repo", "view", FULL, "--json", "nameWithOwner"], check=False)
    if view.returncode:
        run(
            [
                "gh", "repo", "create", FULL, "--public",
                "--description", "Complete 722-record canon-first Inter-Turkic Open Logic reader with Latin, Cyrillic, and Arabic PDFs",
            ]
        )
    remotes = run(["git", "remote"], cwd=REPO).stdout.split()
    if "origin" not in remotes:
        run(["git", "remote", "add", "origin", URL + ".git"], cwd=REPO)
    run(["git", "push", "-u", "origin", "main"], cwd=REPO)
    run(["gh", "repo", "edit", FULL, "--visibility", "public", "--accept-visibility-change-consequences"])
    return commit


def ensure_release() -> None:
    release = run(["gh", "release", "view", TAG, "--repo", FULL, "--json", "tagName"], check=False)
    assets = [str(ARTIFACTS / name) for name in ASSET_NAMES]
    if release.returncode:
        run(
            [
                "gh", "release", "create", TAG, *assets,
                "--repo", FULL,
                "--target", "main",
                "--title", "Complete 722-record Inter-Turkic reader edition",
                "--notes-file", str(REPO / "RELEASE_NOTES.md"),
                "--latest",
            ]
        )
    else:
        run(["gh", "release", "upload", TAG, *assets, "--repo", FULL, "--clobber"])
        run(["gh", "release", "edit", TAG, "--repo", FULL, "--title", "Complete 722-record Inter-Turkic reader edition", "--notes-file", str(REPO / "RELEASE_NOTES.md"), "--latest"])


def verify_public(commit: str) -> dict[str, Any]:
    repository = public_json(f"https://api.github.com/repos/{FULL}")
    if repository.get("private") is not False or repository.get("visibility") != "public":
        raise RuntimeError("GitHub repository is not anonymously public")
    if repository.get("default_branch") != "main":
        raise RuntimeError("GitHub default branch is not main")
    remote_commit = public_json(f"https://api.github.com/repos/{FULL}/commits/main")
    if remote_commit.get("sha") != commit:
        raise RuntimeError("public main commit differs from pushed commit")

    local = local_repo_inventory()
    with tempfile.TemporaryDirectory(prefix="olp0722-github-readback-", dir=HERE) as temp:
        archive_path = Path(temp) / "repo.zip"
        archive_bytes, archive_sha256, archive_url = public_download(
            f"https://api.github.com/repos/{FULL}/zipball/{commit}", archive_path
        )
        with zipfile.ZipFile(archive_path, "r") as archive:
            if archive.testzip() is not None:
                raise RuntimeError("public GitHub repository ZIP failed CRC")
            observed: dict[str, dict[str, Any]] = {}
            for info in archive.infolist():
                if info.is_dir():
                    continue
                parts = Path(info.filename).parts
                relative = Path(*parts[1:]).as_posix()
                raw = archive.read(info)
                observed[relative] = {"bytes": len(raw), "sha256": sha256_bytes(raw)}
    if observed != local:
        missing = sorted(set(local) - set(observed))[:20]
        extra = sorted(set(observed) - set(local))[:20]
        changed = sorted(path for path in set(local) & set(observed) if local[path] != observed[path])[:20]
        raise RuntimeError(f"anonymous repository byte inventory differs: missing={missing} extra={extra} changed={changed}")

    release = public_json(f"https://api.github.com/repos/{FULL}/releases/tags/{TAG}")
    if release.get("draft") or release.get("prerelease") or not release.get("html_url"):
        raise RuntimeError("GitHub release is not a normal public release")
    assets = {item["name"]: item for item in release.get("assets", [])}
    if set(assets) != set(ASSET_NAMES):
        raise RuntimeError(f"GitHub release asset inventory differs: {sorted(assets)}")
    asset_rows: list[dict[str, Any]] = []
    for name in ASSET_NAMES:
        path = ARTIFACTS / name
        expected = {"bytes": path.stat().st_size, "sha256": sha256(path)}
        with tempfile.TemporaryDirectory(prefix="olp0722-github-asset-", dir=HERE) as temp:
            readback = Path(temp) / name
            observed_bytes, observed_sha256, final_url = public_download(
                assets[name]["browser_download_url"], readback
            )
            if {"bytes": observed_bytes, "sha256": observed_sha256} != expected:
                raise RuntimeError(f"anonymous GitHub release-asset readback differs: {name}")
        asset_rows.append(
            {
                "filename": name,
                **expected,
                "download_url": assets[name]["browser_download_url"],
                "resolved_download_url": final_url,
            }
        )
        print(json.dumps({"stage": "github_public_readback", "name": name, **expected}), flush=True)

    content_rows = [{"path": path, **local[path]} for path in sorted(local)]
    receipt = {
        "schema_version": "interturkic-olp0722-github-publication-receipt-v1",
        "repository": URL,
        "visibility": "public",
        "default_branch": "main",
        "commit": commit,
        "tag": TAG,
        "release_url": release["html_url"],
        "repository_zip_readback": {
            "url": archive_url,
            "bytes": archive_bytes,
            "sha256": archive_sha256,
            "files": len(local),
            "content_set_sha256": sha256_bytes(json.dumps(content_rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")),
            "exact_public_byte_inventory": True,
        },
        "release_assets": asset_rows,
        "anonymous_readback": "PASS",
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    FINAL.write_text(json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    shutil.copyfile(FINAL, ARTIFACTS / FINAL.name)
    return receipt


def main() -> int:
    commit = ensure_repository()
    ensure_release()
    receipt = verify_public(commit)
    print(json.dumps({"stage": "github_published_and_verified", "repository": URL, "commit": commit, "release": receipt["release_url"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
