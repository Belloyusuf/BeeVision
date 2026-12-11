#!/bin/bash
# =============================================================================
# BeeVision — PostGIS initialisation script
#
# Runs once when the postgres:16 container is first started.
# Installs the postgis package from apt and creates the extension.
#
# Note: This script runs as the postgres user inside the container.
# It has internet access via Docker's DNS (8.8.8.8 configured in daemon.json).
# It only runs ONCE — on volume creation. Subsequent starts skip it.
# =============================================================================

set -e

echo "BeeVision: Installing PostGIS into PostgreSQL..."

# Install PostGIS package (runs inside the container, not the build)
apt-get update -qq
apt-get install -y --no-install-recommends \
    postgresql-16-postgis-3 \
    postgresql-16-postgis-3-scripts
apt-get clean
rm -rf /var/lib/apt/lists/*

echo "BeeVision: PostGIS installed. Creating extension..."

# Create the PostGIS extension in the beevision database
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE EXTENSION IF NOT EXISTS postgis;
    CREATE EXTENSION IF NOT EXISTS postgis_topology;
    SELECT PostGIS_Full_Version();
EOSQL

echo "BeeVision: PostGIS extension created successfully."
