"""Non-secret identity evidence binding a quality report to one artifact."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

GENERATION_NAME = ".quality_generation"
IDENTITY_NAME = "quality_identity.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def generation_digest(vdir: Path) -> str:
    token = (Path(vdir) / GENERATION_NAME).read_text(encoding="utf-8").strip()
    if not token:
        raise ValueError("quality generation token is empty")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def write_identity_manifest(vdir: Path, video: Path,
                            report_path: Path | None = None) -> Path:
    vdir, video = Path(vdir), Path(video)
    report_path = Path(report_path or vdir / "quality_report.json")
    report_bytes = report_path.read_bytes()
    report = json.loads(report_bytes)
    metadata = report.get("metadata") if isinstance(report, dict) else None
    if not isinstance(metadata, dict):
        raise ValueError("quality report metadata is missing")

    video_id = vdir.name
    fingerprint = sha256_file(video)
    generation = generation_digest(vdir)
    if report.get("video_id") != video_id:
        raise ValueError("quality report video_id does not match its build directory")
    if metadata.get("artifact_fingerprint") != fingerprint:
        raise ValueError("quality report fingerprint does not match the rendered video")
    if metadata.get("build_generation_sha256") != generation:
        raise ValueError("quality report generation digest does not match this build")
    if metadata.get("video_id") != video_id:
        raise ValueError("quality report metadata video_id is missing or mismatched")

    manifest = {
        "schema_version": 1,
        "video_id": video_id,
        "profile": report.get("profile"),
        "artifact_fingerprint": fingerprint,
        "build_generation_sha256": generation,
        "quality_report_sha256": hashlib.sha256(report_bytes).hexdigest(),
    }
    target = vdir / IDENTITY_NAME
    temporary = target.with_name(f".{target.name}.tmp-{os.getpid()}")
    try:
        temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return target


def validate_identity_manifest(path: Path, report_path: Path, *,
                               expected_video_id: str,
                               expected_profile: str,
                               expected_fingerprint: str,
                               expected_generation: str) -> None:
    path, report_path = Path(path), Path(report_path)
    manifest = json.loads(path.read_text(encoding="utf-8"))
    report_bytes = report_path.read_bytes()
    report = json.loads(report_bytes)
    metadata = report.get("metadata") if isinstance(report, dict) else None
    if not isinstance(manifest, dict) or not isinstance(metadata, dict):
        raise ValueError("identity manifest or report metadata is malformed")

    expected = {
        "schema_version": 1,
        "video_id": expected_video_id,
        "profile": expected_profile,
        "artifact_fingerprint": expected_fingerprint,
        "build_generation_sha256": hashlib.sha256(
            expected_generation.encode("utf-8")).hexdigest(),
        "quality_report_sha256": hashlib.sha256(report_bytes).hexdigest(),
    }
    for key, value in expected.items():
        if manifest.get(key) != value:
            raise ValueError(f"identity manifest {key} does not match the expected build")
    if report.get("video_id") != expected_video_id or report.get("profile") != expected_profile:
        raise ValueError("quality report identity does not match the expected build")
    if metadata.get("artifact_fingerprint") != expected_fingerprint:
        raise ValueError("quality report artifact fingerprint is mismatched")
    if metadata.get("build_generation_sha256") != expected["build_generation_sha256"]:
        raise ValueError("quality report generation digest is mismatched")
