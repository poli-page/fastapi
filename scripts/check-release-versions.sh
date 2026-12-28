#!/usr/bin/env bash
# scripts/check-release-versions.sh: a release's major.minor must be the
# pinned API contract's and the required poli-page SDK's.
#
# Usage: scripts/check-release-versions.sh X.Y.Z   (or vX.Y.Z, or a PEP 440
#        prerelease such as 0.13.0rc1)
#
# The package shares its major.minor with the Poli Page API, and integration
# 0.N requires the poli-page SDK 0.N.x. This script:
#   - fails unless README.md and the docs name the release's major.minor, and
#     no longer the previous one outside their compatibility tables;
#   - fails unless pyproject.toml and example-app/pyproject.toml require
#     poli-page as `>=X.Y,<X.(Y+1)` (or `>=X.Y.Z,<X.(Y+1)`) of the release's
#     major.minor, and neither takes it from [tool.uv.sources];
#   - reads the contract commit pinned in api-contract.pin (never its `vX.Y.Z`
#     label), lists the contract repository's tags, and fails unless that
#     commit carries a stable tag vX.Y.Z with the release's major.minor.
# Patch numbers are free.
#
# Run by the Release workflow. It needs Python 3.11+ (tomllib) as `python3`, or
# as $PYTHON. API_CONTRACT_REMOTE overrides the contract repository (to check
# against a local one).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REMOTE="${API_CONTRACT_REMOTE:-https://github.com/poli-page/api-contract.git}"
PYTHON="${PYTHON:-python3}"

fail() { echo "check-release-versions: $1" >&2; exit 1; }

[ "$#" -eq 1 ] || fail "usage: $(basename "$0") X.Y.Z"
version="${1#v}"
# X.Y.Z, then an optional PEP 440 pre-, post- or dev-release suffix.
if ! [[ "$version" =~ ^([0-9]+)\.([0-9]+)\.[0-9]+((a|b|rc)[0-9]+)?(\.post[0-9]+)?(\.dev[0-9]+)?$ ]]; then
    fail "release version '$1' is not X.Y.Z"
fi
release_major="${BASH_REMATCH[1]}"
release_minor_num="${BASH_REMATCH[2]}"
release_minor="$release_major.$release_minor_num"
next_minor="$release_major.$((10#$release_minor_num + 1))"

# The poli-page requirement of a pyproject.toml's [project].dependencies, with
# its whitespace removed; nothing when there is none, an error when there are
# several, or when [tool.uv.sources] takes it from elsewhere than PyPI: the tests
# would run on another SDK than the one the release installs. The name is
# compared in its PEP 503 normalized form.
sdk_requirement_of() {
    "$PYTHON" - "$1" <<'EOF'
import re, sys, tomllib

def is_sdk(name):
    return re.sub(r"[-_.]+", "-", name).lower() == "poli-page"

with open(sys.argv[1], "rb") as f:
    manifest = tomllib.load(f)
if any(is_sdk(name) for name in manifest.get("tool", {}).get("uv", {}).get("sources", {})):
    sys.exit(f"{sys.argv[1]} takes poli-page from [tool.uv.sources], not from PyPI: remove it, then run uv lock")
found = []
for dep in manifest.get("project", {}).get("dependencies", []):
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", dep)
    if m and is_sdk(m.group(1)):
        found.append(re.sub(r"\s+", "", dep[m.end():]))
if len(found) > 1:
    sys.exit(f"{sys.argv[1]} requires poli-page {len(found)} times")
if found:
    print(found[0])
EOF
}

# poli-page: `>=X.Y` or `>=X.Y.Z`, and `<X.(Y+1)` or `<X.(Y+1).0`, in either
# order, with nothing else (no extras, markers or other specifiers).
lower="(>=${release_major}\\.${release_minor_num}(\\.[0-9]+)?)"
upper="(<${release_major}\\.$((10#$release_minor_num + 1))(\\.0)?)"
for manifest in pyproject.toml example-app/pyproject.toml; do
    [ -f "$REPO_ROOT/$manifest" ] || fail "$manifest is missing"
    constraint="$(sdk_requirement_of "$REPO_ROOT/$manifest")" || fail "cannot read the poli-page requirement of $manifest"
    [ -n "$constraint" ] || fail "$manifest does not require poli-page"
    if ! [[ "$constraint" =~ ^($lower,$upper|$upper,$lower)$ ]]; then
        hint="require poli-page >=$release_minor,<$next_minor"
        if [[ "$constraint" =~ \>=([0-9]+)\.([0-9]+) ]] && [ "${BASH_REMATCH[1]}.${BASH_REMATCH[2]}" != "$release_minor" ]; then
            hint="$hint, or release v${BASH_REMATCH[1]}.${BASH_REMATCH[2]}.x"
        fi
        fail "release v$version needs poli-page >=$release_minor,<$next_minor, but $manifest requires poli-page '$constraint': $hint"
    fi
done
echo "poli-page >=$release_minor,<$next_minor is required, matching release v$version"

# README.md and the docs name the release's minor, and no longer the one before
# it (rows of a compatibility table and the migration guide aside).
previous_minor="$(sed -n 's/^## \[\([0-9]*\.[0-9]*\)\..*/\1/p' "$REPO_ROOT/CHANGELOG.md" | grep -vxF "$release_minor" | sed 1q || true)"
lines_naming() { # lines_naming <X.Y> <file>...
    (cd "$REPO_ROOT" && grep -HnE "(^|[^0-9.])${1/./\\.}([^0-9]|$)" -- "${@:2}" | grep -vE '^[^:]+:[0-9]+:[[:space:]]*\|' || true)
}
docs=docs/src/content/docs
for page in README.md "$docs"/{getting-started/install,reference/sdk,support/changelog}.mdx; do
    [ -f "$REPO_ROOT/$page" ] || fail "$page not found"
    [ -n "$(lines_naming "$release_minor" "$page")" ] || fail "$page does not name $release_minor: update the versions it states"
done
if [ -n "$previous_minor" ]; then
    pages=()
    while IFS= read -r page; do pages+=("$page"); done < <(git -C "$REPO_ROOT" ls-files -- README.md "$docs" | grep -vF "$docs/support/migration.mdx")
    stale="$(lines_naming "$previous_minor" "${pages[@]}")"
    if [ -n "$stale" ]; then
        echo "$stale" >&2
        fail "the lines above still name $previous_minor, the minor before release v$version"
    fi
fi
echo "README.md and the docs name $release_minor"

# The first line of api-contract.pin: "<40-hex commit> vX.Y.Z", read by every workflow that runs the contract.
contract_sha="$(sed -n '1s/^\([0-9a-f]\{40\}\) v[0-9][0-9A-Za-z.-]*$/\1/p' "$REPO_ROOT/api-contract.pin" 2>/dev/null || true)"
[ -n "$contract_sha" ] || fail "api-contract.pin: the first line must be '<40-hex commit> vX.Y.Z'"

tags="$(git ls-remote --tags "$REMOTE")" || fail "cannot list the tags of $REMOTE"

# An annotated tag is listed twice: its own object, then `^{}` with the commit
# it points at. A lightweight tag is listed once, with its commit.
stable_tags="$(
    awk -v sha="$contract_sha" '$1 == sha { ref = $2; sub(/^refs\/tags\//, "", ref); sub(/\^\{\}$/, "", ref); print ref }' <<<"$tags" \
        | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sort -u -V || true
)"
short_sha="${contract_sha:0:8}"
if [ -z "$stable_tags" ]; then
    fail "release v$version needs the API contract v$release_minor.x, but the pinned contract commit $short_sha has no stable vX.Y.Z tag: pin a released contract"
fi

while IFS= read -r tag; do
    if [[ "$tag" =~ ^v([0-9]+)\.([0-9]+)\. ]] && [ "${BASH_REMATCH[1]}.${BASH_REMATCH[2]}" = "$release_minor" ]; then
        echo "API contract $tag ($short_sha) matches release v$version"
        exit 0
    fi
done <<<"$stable_tags"

pinned="$(tr '\n' ' ' <<<"$stable_tags" | sed 's/ $//')"
# The newest of the commit's tags, which may carry two (an unchanged contract).
[[ "$(tail -n 1 <<<"$stable_tags")" =~ ^v([0-9]+)\.([0-9]+)\. ]]
fail "release v$version and the pinned API contract $pinned ($short_sha) differ in major.minor: pin the contract v$release_minor.x, or release v${BASH_REMATCH[1]}.${BASH_REMATCH[2]}.x"
