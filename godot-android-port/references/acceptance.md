# Release checks, consent and handoff

`finish.py` checks the candidate format, not distribution policy. Compare the observed package, version, certificate SHA-256, SDK range, permissions, orientation and launcher target against a pre-recorded expectation. Verify the digest of the actual file being shared. A v2/v3 pass is not proof of the intended identity. For an update compare a trusted previous release and require the expected signer or an independently reviewed signing lineage. Never reuse the disposable test key. Keep real signing material outside the project, caches and work directory. Resolve unexpected permissions before installation.

The template verifier is deliberately narrow. Its 4 KiB ZIP-offset check for uncompressed libraries does not establish 16 KiB page support. If required, verify ZIP alignment and ELF load segment alignment separately with appropriate Android build tools, then test a matching device. If unavailable, report the gap. Do not claim store compliance.

## Suggested device test, only with permission

- No automation: have the user confirm the file selected, installer result, version and foreground scene. Label these user reports. Accessibility: compare foreground package and successive screenshots; confirm physical and screenshot coordinates before interaction. With separately granted device tools, inspect only this app's logs, package and exit data. Never bypass an installer restriction or collect unrelated private information.
- Confirm cold start up to three times when feasible. Check the intended scene at two times, two meaningful actions, and independent finger release in both orders. Distinguish demo, menu and core play. N/A for noninteractive elements, untested for missing evidence.
- Test HOME for 10–15 seconds and return three times; back and reopen; observe a two-minute short run, five minutes for priority cases. Record checkpoints rather than inferring stability from waiting. Measure sound and frame times independently. No silent cleanup of installed packages or user data.

## Copy into the handoff, one row per claimed result

| Test | Expected | Observed | Evidence | PASS / FAIL / BLOCKED / UNTESTED / N/A |
| --- | --- | --- | --- | --- |
| Start scene | | | | UNTESTED |
| Required assets | | | | UNTESTED |
| Core action and release | | | | UNTESTED |
| Device and resume | | | | UNTESTED |

Include source revision, original vs adapted copy, changes, tool revision, build ID, stage logs, package digest, test or release key type, remaining issues and next safe step. Keep build and verification JSON intact. A checkpoint is not a success claim. On interruption recheck hashes; use a new work directory for changed inputs or failed output. If only an unsigned file and a verified unsigned state remain, review before a single finish operation. Never overwrite an existing candidate.

## Optional release comparison

Append the absolute path of an independently prepared JSON policy after the alias: `python3 -I "$D/finish.py" "$W" "$K" "$A" "$POLICY"`. Required fields: `package` (string), `signer_sha256` (trusted certificate digest without colons), `permissions` (exact list of permission names), `min_sdk` and `target_sdk` (integers), `orientation` (manifest integer, null if absent). The unsigned manifest and the keystore alias certificate are checked before signing. The verifier then compares the signed manifest, actual signer and all non-signature payload bytes again. This is not a sandbox. Do not put the keystore in the source tree, cache or work area. Policy mismatch prevents promotion of candidate.apk. A crash can interrupt publication; never use a leftover file. Signing locks the work directory; an occupied lock means wait for the original process, not start another writer. Do not derive expectations from the candidate under test. Without this option manual comparison is mandatory. Verify prior versions and signing lineage separately. Local manifests detect accidental drift, not coordinated tampering. Keep the entire work directory private.
