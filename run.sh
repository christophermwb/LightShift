#!/usr/bin/env bash
# Run LightShift from the source tree.
cd "$(dirname "$0")" && exec python3 -m lightshift "$@"
