#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat >&2 <<'USAGE'
Usage: ./release X.Y.Z       Release version X.Y.Z from main on origin
       ./release prerelease  Publish a prerelease of main on origin
USAGE
    exit 2
}

[[ $# -eq 1 ]] || usage
if [[ "$1" != prerelease && ! "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    usage
fi

if [[ "$1" == prerelease ]]; then
    gh workflow run publish.yml --ref main
else
    gh workflow run publish.yml --ref main -f "version=$1"
fi
