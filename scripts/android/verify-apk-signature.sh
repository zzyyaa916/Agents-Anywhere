#!/usr/bin/env bash
# Usage: verify-apk-signature.sh <apk> <keystore.p12>
# Env: ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS, ANDROID_HOME.
# Compares the APK signer's SHA-256 cert fingerprint with the keystore's.
# Result: match / MISMATCH / SCRIPT ERROR (a fingerprint could not be read).
set -uo pipefail
apk="$1"; ks="$2"
summary="${GITHUB_STEP_SUMMARY:-/dev/null}"
norm() { tr -d ': \n' | tr 'a-f' 'A-F'; }

apksigner=$(ls "$ANDROID_HOME"/build-tools/*/apksigner 2>/dev/null | sort -V | tail -1)
if [[ -n "$apksigner" ]]; then
  apk_out=$("$apksigner" verify --print-certs "$apk" 2>&1); apk_rc=$?
else
  apk_out="apksigner not found under $ANDROID_HOME/build-tools"; apk_rc=127
fi
# Line format varies ("Signer #1 certificate ..." / "Signer (minSdkVersion=...) certificate ...").
apk_fp=$(grep -m1 -E 'certificate SHA-256 digest: ' <<<"$apk_out" | sed 's/.*SHA-256 digest: //' | norm)
ks_fp=$(keytool -list -v -storetype PKCS12 -keystore "$ks" -storepass:env ANDROID_KEYSTORE_PASSWORD \
  -alias "$ANDROID_KEY_ALIAS" 2>&1 | sed -n 's/^[[:space:]]*SHA256: //p' | head -1 | norm)

if [[ -z "$apk_fp" || -z "$ks_fp" ]]; then status="SCRIPT ERROR (fingerprint not read)"
elif [[ "$apk_fp" == "$ks_fp" ]]; then status=match
else status=MISMATCH; fi

{
  echo "### APK signature check: $status"
  echo "- APK files in outputs dir:"
  for f in "$(dirname "$apk")"/*.apk; do echo "  - \`$(basename "$f")\`"; done
  echo "- Verified APK: \`$(basename "$apk")\`"
  echo "- APK signer SHA-256: \`${apk_fp:-<empty>}\`"
  echo "- Keystore cert SHA-256: \`${ks_fp:-<empty>}\`"
  echo "- apksigner: \`${apksigner:-<none>}\` (exit $apk_rc)"
  echo
  echo '```'
  echo "$apk_out"
  echo '```'
} | tee -a "$summary"
[[ $status == match ]]
