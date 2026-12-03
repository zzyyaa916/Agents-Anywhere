#!/usr/bin/env bash
# Usage: verify-apk-signature.sh <apk> <keystore.p12>
# Env: ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS. Fails if the APK signer's
# SHA-256 cert fingerprint differs from the keystore's; appends both to the job summary.
set -euo pipefail
apk="$1"; ks="$2"
apksigner=$(ls "$ANDROID_HOME"/build-tools/*/apksigner | sort -V | tail -1)
norm() { tr -d ': \n' | tr 'a-f' 'A-F'; }
apk_fp=$("$apksigner" verify --print-certs "$apk" | sed -n 's/^Signer #1 certificate SHA-256 digest: //p' | norm)
ks_fp=$(keytool -list -v -storetype PKCS12 -keystore "$ks" -storepass:env ANDROID_KEYSTORE_PASSWORD \
  -alias "$ANDROID_KEY_ALIAS" | sed -n 's/^[[:space:]]*SHA256: //p' | head -1 | norm)
status=match; [[ -n "$apk_fp" && "$apk_fp" == "$ks_fp" ]] || status=MISMATCH
{
  echo "### APK signature check: $status"
  echo "- APK: \`$(basename "$apk")\`"
  echo "- APK signer SHA-256: \`$apk_fp\`"
  echo "- Keystore cert SHA-256: \`$ks_fp\`"
} | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
[[ $status == match ]]
