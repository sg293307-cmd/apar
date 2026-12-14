Place the institutional TLS certificate here before starting Nginx:

  nginx/certs/fullchain.pem
  nginx/certs/privkey.pem

For a local evaluation, run ./scripts/make-self-signed-cert.sh from the
repository root. Certificate and key files are ignored by git.
