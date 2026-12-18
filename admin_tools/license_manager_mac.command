#!/bin/bash
cd "$(dirname "$0")/.."
python3 admin_tools/license_manager.py "$@"
