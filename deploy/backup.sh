#!/bin/sh
# Saves the database and all photos. Usage: sh deploy/backup.sh [folder]
# The files hold private data, so only the current user can read them.
set -eu
cd "$(dirname "$0")/.."
folder="${1:-backups}"
name="$folder/karayalo-$(date +%Y-%m-%d-%H%M)"
umask 077
mkdir -p "$folder"

# Each file gets its real name only when it is complete.
docker compose exec -T db pg_dump -U karayalo -Fc karayalo > "$name.dump.part"
mv "$name.dump.part" "$name.dump"
docker compose exec -T app tar -C /data -cz . > "$name-photos.tar.gz.part"
mv "$name-photos.tar.gz.part" "$name-photos.tar.gz"

# Keep two weeks.
find "$folder" -name "karayalo-*" -type f -mtime +14 -delete
echo "Saved $name.dump and $name-photos.tar.gz"
