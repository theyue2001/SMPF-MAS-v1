#!/bin/sh
# Generated: starts Claude Code in this execution package after the isolation preflight.
# Project settings only (user/local settings ignored), no MCP servers, no browser, four tools.
set -eu
cd "$(dirname "$0")"
exec "/opt/miniconda3/bin/python" -I -c "import sys; sys.path.insert(0, '.'); from smpf_mas.isolation.package import launch_main; sys.exit(launch_main(sys.argv[1:]))" "$@"
