#!/usr/bin/env python3
"""Choose a monotonic update-channel release; never replace or downgrade a published core."""
import json
import re
import sys

UPSTREAM = re.compile(r"v(\d+)\.(\d+)\.(\d+)-zxsec\.(\d+)")
CHANNEL = re.compile(r"hy2-zxsec-exp([1-9]\d*)")
BASELINE_TAG = "v1.14.12-zxsec.2"
BASELINE_SHA = "c07be6ae6f01d985999e50d64c285a4f0737c0b6"

def require(ok, message):
    if not ok:
        raise SystemExit(message)

def version_tuple(tag):
    m = UPSTREAM.fullmatch(tag)
    require(m, f"Unsupported upstream release format: {tag!r}")
    return tuple(map(int, m.groups()))

def plan(upstream, releases):
    upstream_tag = upstream["tag_name"]
    current = version_tuple(upstream_tag)
    require(upstream.get("draft") is False and upstream.get("prerelease") is False,
            "Upstream release is not stable")
    candidates = []
    for rel in releases:
        m = CHANNEL.fullmatch(rel["tag_name"])
        if m and not rel["draft"] and rel["prerelease"]:
            candidates.append((int(m[1]), rel))
    require(candidates, "No known update-channel baseline")
    number, last = max(candidates, key=lambda pair: pair[0])
    require(number >= 2, "EXP2 baseline required")
    if number == 2:
        old_tag, old_sha = BASELINE_TAG, BASELINE_SHA
    else:
        body = last.get("body") or ""
        tags = re.findall(r"^ZXSEC_UPSTREAM_TAG=(\S+)$", body, re.M)
        shas = re.findall(r"^ZXSEC_UPSTREAM_SHA=([0-9a-f]{40})$", body, re.M)
        require(len(tags) == 1 and len(shas) == 1, "Missing trusted tracker release metadata")
        old_tag, old_sha = tags[0], shas[0]
    previous = version_tuple(old_tag)
    require(current >= previous, "Upstream version moved backwards; retaining current core")
    changed = current > previous
    target = number + int(changed)
    tag = f"hy2-zxsec-exp{target}"
    if changed:
        require(not any(r["tag_name"] == tag for r in releases),
                f"Release {tag} already exists (possibly draft); review before retry")
    return dict(publish=str(changed).lower(), tag=tag,
                version=f"{current[0]}.{current[1]}.{current[2]}-zxsec-hy2.exp{target}",
                upstream_tag=upstream_tag, previous_sha=old_sha)

if __name__ == "__main__":
    with open(sys.argv[1]) as a, open(sys.argv[2]) as b:
        result = plan(json.load(a), json.load(b))
    for key, value in result.items():
        print(f"{key}={value}")
