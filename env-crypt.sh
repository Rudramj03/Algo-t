#!/usr/bin/env bash
# Encrypt / decrypt the .env file as an AES-256 backup (.env.enc).
# On encrypt the plaintext .env is securely shredded; run decrypt to
# restore it before starting the app.
#
#   ./env-crypt.sh encrypt   # .env      -> .env.enc  (prompts for passphrase)
#   ./env-crypt.sh decrypt   # .env.enc  -> .env      (prompts for passphrase)
#
# Uses PBKDF2 (250k iterations) + salt. Decrypt MUST use the same params,
# which this script guarantees. Keep your passphrase safe: it is the ONLY
# way to recover the file.
set -euo pipefail

cd "$(dirname "$0")"

CIPHER=(-aes-256-cbc -md sha512 -pbkdf2 -iter 250000 -salt)
PLAIN=".env"
ENC=".env.enc"

case "${1:-}" in
  encrypt)
    if [[ ! -f "$PLAIN" ]]; then echo "No $PLAIN found." >&2; exit 1; fi
    openssl enc "${CIPHER[@]}" -in "$PLAIN" -out "$ENC"
    echo "Encrypted $PLAIN -> $ENC"
    # Securely remove the plaintext now that the encrypted copy exists.
    if command -v shred >/dev/null 2>&1; then
      shred -u "$PLAIN"
    else
      # Fallback for systems without shred (e.g. macOS): overwrite then delete.
      dd if=/dev/urandom of="$PLAIN" bs=1k count=$(( ($(wc -c < "$PLAIN") / 1024) + 1 )) conv=notrunc 2>/dev/null
      rm -f "$PLAIN"
    fi
    echo "Shredded plaintext $PLAIN"
    ;;
  decrypt)
    if [[ ! -f "$ENC" ]]; then echo "No $ENC found." >&2; exit 1; fi
    if [[ -f "$PLAIN" ]]; then
      cp "$PLAIN" "$PLAIN.bak.$(date +%s)"
      echo "Existing $PLAIN backed up before overwrite."
    fi
    openssl enc -d "${CIPHER[@]}" -in "$ENC" -out "$PLAIN"
    echo "Decrypted $ENC -> $PLAIN"
    ;;
  *)
    echo "Usage: $0 {encrypt|decrypt}" >&2
    exit 1
    ;;
esac
