"""Approval of a SAFE_BRINGUP build. **This module only checks an approval; nothing in SPADE writes one.**

The file is a YAML written by hand by the person responsible, next to the board:

    approved_by:      full name
    date:             YYYY-MM-DD
    artifact_id:      id of the artifact's manifest
    params_sha256:    hash of the artifact's params.json
    profile_sha256:   hash of the motor profile
    statement:        I have read docs/MOTOR_TWIN.md, section "Before energizing a motor"

It must come from a person who is present. Without it the core does not compile in that mode."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import yaml

APPROVER = "Luciano Radrigan"
FIELDS = ("approved_by", "date", "artifact_id", "params_sha256", "profile_sha256", "statement")


def check(approval: dict | None, manifest: dict) -> list[str]:
    """Reasons why the approval is not valid for this artifact; empty when it is."""
    if not approval:
        return ["there is no approval file"]
    if not isinstance(approval, dict):
        return ["the approval file is not a list of fields"]
    bad = [f"missing field {k}" for k in FIELDS if not approval.get(k)]
    if approval.get("approved_by") != APPROVER:
        bad.append("it is not signed by the responsible person")
    if approval.get("artifact_id") != manifest["id"]:
        bad.append("it is for another artifact")
    if approval.get("params_sha256") != manifest["files"]["params.json"]:
        bad.append("the artifact's hash does not match")
    if approval.get("profile_sha256") != manifest["profile"]["sha256"]:
        bad.append("the profile's hash does not match")
    try:
        if dt.date.fromisoformat(str(approval.get("date"))) > dt.date.today():
            bad.append("its date is in the future")
    except ValueError:
        bad.append("its date is not valid")
    return bad


def read(path) -> dict | None:
    path = Path(path) if path else None
    if path is None or not path.is_file():
        return None
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return {}


def build_flags(path, manifest: dict) -> list[str]:
    """Compiler flags of a SAFE_BRINGUP build. Raises ``PermissionError`` without a valid approval."""
    bad = check(read(path), manifest)
    if bad:
        raise PermissionError("SAFE_BRINGUP is not approved: " + "; ".join(bad))
    return ["-DSPADE_BUILD_MODE=1", f"-DSPADE_APPROVED_ARTIFACT={manifest['id']}", f"-DSPADE_APPROVED_PROFILE={manifest['profile']['sha256']}"]
