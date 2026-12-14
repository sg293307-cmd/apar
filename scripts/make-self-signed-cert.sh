#!/usr/bin/env bash
# Generate a local self-signed TLS certificate for the Nginx container.
# Production: replace these files with the institutional certificate.
set -euo pipefail

dir="${1:-$(cd "$(dirname "$0")/../nginx/certs" && pwd)}"
host="${APAR_HOST:-localhost}"
mkdir -p "$dir"

if [ -f "$dir/fullchain.pem" ] && [ -f "$dir/privkey.pem" ]; then
  echo "Certificates already exist in $dir; not overwriting."
  exit 0
fi

openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
  -keyout "$dir/privkey.pem" \
  -out "$dir/fullchain.pem" \
  -subj "/C=IN/ST=Bihar/L=Patna/O=NIT Patna/CN=$host" \
  -addext "subjectAltName=DNS:$host,DNS:localhost,IP:127.0.0.1"

chmod 600 "$dir/privkey.pem"
echo "Created self-signed certificate for $host in $dir"
echo "Browsers will warn until you install the certificate or use an institutional one."
