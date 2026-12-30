#!/bin/bash
# Runs once on first DB init. Keep container-local socket access convenient,
# but require password authentication for every network connection.
set -e

cat > "$PGDATA/pg_hba.conf" << 'EOF'
# TYPE  DATABASE  USER  ADDRESS  METHOD
local   all       all            trust
host    all       all  all       scram-sha-256
EOF

echo "pg_hba.conf configured for SCRAM network authentication."
