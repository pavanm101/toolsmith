#!/bin/sh
set -e

# The seed container writes live keys here. Source them before the agent runs.
if [ -f /run/toolsmith/env ]; then
  set -a
  . /run/toolsmith/env
  set +a
fi

exec python examples/support_agent.py --audit /app/data/toolsmith.jsonl
