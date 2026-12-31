---
name: godot-android-port
description: 用 Minis（OpenMinis）在安卓手机上检查 Godot 源工程、移植游戏、适配触屏，在本地打包、签名并验证 ARM64 APK，排查资源丢失、黑屏和闪退。Port Godot games to Android, export and verify APKs on-device; diagnose glibc, SDK, signing and touch issues. Automate Godot 4.8 standard GDScript without Gradle; assess other versions first.
version: 0.9.7
triggers: Godot安卓移植, Godot APK, 导出APK, 触屏适配, 黑屏, 闪退, APK签名
---
# Godot Android port on Minis

Read this file and the bundled scripts before executing anything. Respond in the user's language. State the goal, intended changes, evidence and blockers. For assessment only, stop after step 1. Build only reviewed projects. Never run stale scripts from another project. Group short shell checks, but keep each stage's exit code, logs and SHA-256; don't hide failures behind pipes.

## 1. Read-only triage

Use source the user is entitled to use. Do not reconstruct source from commercial APKs or fetch protected music. List missing assets; do not delete audio by extension. Before extracting an archive, check CRC, expanded size and space. Reject absolute paths, backslashes, traversal, links and duplicate names. Extract into a fresh directory.

Set `SRC` to the absolute directory containing `project.godot`. Use these definitions in each new shell:

```sh
D=/var/minis/skills/godot-android-port/scripts
qa() { python3 -I "$D/qa.py" "$@"; }
qa inspect "$SRC"
```

- Review features, main scene, autoloads, physics, orientation, renderer overrides, resource filters and dynamically loaded files. Resolve ambiguous versions first. Route non-4.8, C#, GDExtension, `addons` (even if disabled), plugins, Gradle, AAB, existing presets and custom filters to manual review. Do not force a conversion. Import can execute project code. Review tool scripts and plugins first; PRoot is **not** a security boundary. Do not run untrusted projects.
- Check `input_audit` against the source, including `get_action_raw_strength` and indirect input. Read `input_audit`: actions, event types, code references, touch buttons and `skipped`. `keyboard_only_no_explicit_touch_mapping` flags a likely gap; `no_explicit_touch_mapping_detected` is inconclusive. `touch_mapping_declared` is a clue, not proof. Static checks can miss runtime bindings, binary assets and files over 2 MB or match unused scenes, strings and comments. Compare the main scene and gameplay scripts. Record menus, core play and multitouch separately; mark noninteractive demos N/A.

### Decision gate (read `references/triage.md` before building)

`qa inspect` returns 2 STOP, 3 REVIEW, 0 STATIC_ONLY. Other nonzero results are failures. Never treat 0 as proof of safe code or working gameplay. If the only concerns are raw or dynamic reads, follow the exact review process there. Otherwise stop automatic export until independently resolved. No switches override plugins, tool scripts, existing presets or unsupported features.

## 2. Check tools and cache

Check ARM64 (`aarch64`), disk space and `python3 rg curl ar xz zstd readelf java keytool adb`. Install only missing Alpine packages: `python3 ripgrep curl binutils xz zstd openjdk17-jdk android-tools`. Java 17 and `/usr/bin/adb` are required. Keep tools outside the project. Announce the initial download (~170 MiB) first. Default shared cache: `/var/minis/shared/godot-cache`. Override with `GODOT_PORT_CACHE` in every shell if needed. Use a trusted private cache. The scripts pin the extracted inventory and check the path-specific SDK wrapper separately. If a cache was moved, rebuild it from verified downloads; never edit its inventory.

```sh
python3 -I "$D/port.py" setup  # add --offline for a populated cache
python3 -I "$D/port.py" doctor
```

Check each result before continuing. Stop on hash, version or library failure. Do not bypass `scripts/toolchain.json`. Prefer the automatic path below; the manual notes are alternatives, not additional runs.

## 3. Build in isolation

For clean projects needing no special filters or edits, choose a **new, nonexistent** absolute work directory `W` outside the source. Use the actual application ID, integer version code and version name, not the examples. Each rebuild requires a new `W`. Do not overwrite original files. For a new environment, run the original Node probe in `references/first-run.md`. Keep SRC and W intact at their original locations through signing. Do not reuse v0.9.6 state.

```sh
python3 -I "$D/port.py" build "$SRC" "$W" org.example.app 1 1.0
```

For approved raw data repeat `--raw relative/path.dat` for each required file. Use `--review-dynamic` only after resolving every dynamic path. Repeat `--expect EXACT_MARKER` for predeclared project assertions in the start phase. Example for a reviewed probe, **instead** of the previous command:

```sh
python3 -I "$D/port.py" build "$SRC" "$W" org.example.probe 1 1.0 --raw rules.dat --expect LEVEL_READY
```

Read `references/gameplay.md` for input adaptation, assertions or UI changes. Read `references/diagnostics.md` on failure, black screen, slow rendering or unexpected warnings. Use `references/acceptance.md` before signing, testing or handoff. Do not promote stage completion to gameplay success.

This stages a copy, imports, starts headless and exports **unsigned**. Inspect `build-state.json`, `inputs.json`, and each phase's `.log` and `.stderr.log`. A nonzero exit or engine error blocks progress. Review ambiguous `ERROR:` lines in standard output or mixed logs manually **before signing**. Fontconfig warnings alone do not establish failure; check fonts on device. A refused ADB connection on port 5037 is not an export failure or evidence of a device pass.

For adaptation, use a separate reviewed source copy and separate results. Preserve physics and graphics by default. Change `application/run/max_fps` or `display/window/handheld/orientation` only as needed; check for script overrides. Test existing touch first. For keyboard/mouse gameplay, bind visible `TouchScreenButton.action` nodes on a `CanvasLayer` to existing InputMap actions. Track fingers by index, reset on release or focus loss. Test simultaneous touches, staggered release, widescreen and safe areas. Add project-specific assertions for scene readiness, two input paths and scene changes. Require explicit success markers; process exit alone is not an assertion.

## 4. Sign and verify

Open `W/package-audit.json` **before signing**: check actual permissions, SDK, launcher target, orientation, package, version and individual payload paths against the plan. See `references/first-run.md` for a summary command. Review a fresh unsigned artifact from this run only. Reconcile the phase exit codes, asset count, actual start markers and input hashes. Never repair a failed state by editing JSON. The automatic signer rechecks these facts, six logs, source and staged snapshots, the preset, package inventory and `build-seal.json`. A seal detects accidental edits; it is not a signature. Keep paths and reports private. Choose **one** route. For testing, use a disposable key, never an upgrade key:

```sh
python3 -I "$D/finish.py" "$W" --test
```

Before signing, recheck phase log and input integrity and inspect intended permissions, SDK and identity. Sign in private staging; checks precede promotion. If interrupted, never install a leftover file or reuse the directory. Only a matching verification.json from a successful finish counts. See `references/acceptance.md` for optional machine comparison with an approved release policy.

For a real release, use `python3 -I "$D/finish.py" "$W" "$K" "$A"` only with the user's external keystore `K`, alias `A` and securely provided environment variables `PORT_STORE` and `PORT_KEY`. Never print secrets, put them in scripts or logs, or enable shell tracing. Verify old certificate, package identity and increasing version code before updates. Do not sign twice.

Require exit 0 and match `sha256sum "$W/candidate.apk"` to `verification.json`. Check ZIP/CRC, payload, ARM64 only, v2 and v3 signatures, expected signer fingerprint, package and versions, SDK levels, permissions, non-debuggable flag, launcher alias target and orientation. The included binary manifest reader targets these templates only. If `extractNativeLibs=false`, verify native libraries are uncompressed and correctly aligned for target devices. State any missing checks; a candidate is not a tested release.

## 5. Optional device test and handoff

Obtain explicit consent. Confirm digest, unique package, signature, origin and permissions. Offer `minis-open "$W/candidate.apk"` for preview or have the user save it and use the system installer. Cancel unexpected updates or permissions. Never auto-confirm, replace an existing app, clear data, uninstall or bypass restrictions. PRoot paths are not Android shell paths.

Launch from the home screen. Verify foreground package and first rendered scene, then core interaction, sound, HOME/resume and relaunch. With permission use `android-a11y-cli ui info --compact` or `android-a11y-cli ui screenshot`; account for screenshot scaling and protect personal content. Activity start time, refresh rate and FPS caps are not measured frame times.

Recheck source hashes. The automatic route appends checkpoint notes, not device results. Keep build-state.json as unsigned evidence after signing and use verification.json for package verification. Maintain `W/WORKLOG.md`, `HANDOFF.md` and `build-state.json` with input hashes, tool versions, parameters, stage status, artifact digests, gaps and next steps. Record install, launch, sound, touch, frame time and upgrade separately; leave untested items marked untested. Revalidate hashes on resume; restart affected stages in a new directory. Never reuse failed output or publish automatically.

## Manual fallback and diagnostics

Use `doctor`'s `cache` field as absolute `R` after validation:

```sh
G=$R/godot T=$R/release.apk L=$R/lib LD=$R/lib/ld-linux-aarch64.so.1 J=$R/apksigner.jar
```

If preparing tools manually, use official `godotengine/godot` release `4.8-stable`, prefix `Godot_v4.8-stable_`, suffixes and SHA-256:

- `linux.arm64.zip` → `0d9b5588338eec74d190e0b48f2c5667a67dbfc6571be2ef1372a1363fdda8eb`
- `android_release.perfetto.apk` → `530c649826e51a357093ad8a2f8d00ced04e4a811659291080968cc192c51f01`

The original template may be unsigned. For a manual sysroot, set `L` to its `lib/aarch64-linux-gnu:usr/lib/aarch64-linux-gnu` pair (both absolute), `LD` to its loader. Extract only verified Ubuntu Jammy ARM64 libraries (libc6, libgcc-s1, fontconfig, freetype, expat, png, brotli, bz2, zlib and transitive dependencies). Preserve SONAME links. No postinstall scripts or mixed Alpine libraries. `readelf` NEEDED misses dlopen. For crashes inspect `calling init`, missing libraries and exit codes, not the version line alone.

Use Debian apksigner 35.0.2 and matching apksig.jar with Java 17. Check `java -jar "$J" version`. Template SDK `$R/sdk` needs `platform-tools/adb` linked to host adb, executable `build-tools/36.1.0/apksigner` forwarding to `exec java -jar /absolute/path/to/apksigner.jar "$@"`, `cmdline-tools/latest` and `platforms/android-36`. This is not a full SDK.

Create private external `W`, set `P=$W/project H=$W/home`. Hash the source. Copy to fresh `P` without following links, excluding `.git`, `.godot`, keys, credentials and output; preserve `.gdignore`, UIDs, import settings and declarations. Edit only `P`. In `H/config/godot/editor_settings-4.8.tres` use `[gd_resource type="EditorSettings" format=3]`, `[resource]`, and quoted absolute `export/android/java_sdk_path` and `export/android/android_sdk_path` values (`/usr/lib/jvm/java-17-openjdk` and the template SDK).

Keep non-Android presets. Use one Android preset with `all_resources` and reviewed filters for dynamic data. Set `custom_template/release` to `T`, `gradle_build/use_gradle_build=false`, ARM64 only, `package/signed=false`, actual `package/unique_name`, `version/code`, `version/name`. Use the preset in `scripts/port.py` as reference.

```sh
go() { timeout 420 env -i HOME="$H" PATH=/usr/bin:/bin LANG=C.UTF-8 XDG_CONFIG_HOME="$H/config" XDG_DATA_HOME="$H/data" XDG_CACHE_HOME="$H/cache" LD_DEBUG=libs "$LD" --inhibit-cache --library-path "$L" "$G" --headless --path "$P" "$@"; }
```

Run `go --version` (expect `4.8.stable.official`), `go --editor --import`, `go --quit-after 90`, `go --script /absolute/path/to/test.gd`, then `go --export-release Android "$W/unsigned.apk"`. Use fresh outputs. Log each command separately, check exit and run `qa log /path/to/log` before continuing.

Manual signing **instead of** `finish.py`: for a disposable test key only, set `K` to a new path in an external private temporary directory, set `A` and securely supply the same random passphrase in both variables. Run `keytool -genkeypair -keystore "$K" -alias "$A" -keyalg RSA -keysize 2048 -validity 60 -dname 'CN=Local Trial' -storepass:env PORT_STORE -keypass:env PORT_KEY`. Remove only this disposable key after use.

```sh
java -jar "$J" sign --ks "$K" --ks-key-alias "$A" --ks-pass env:PORT_STORE --key-pass env:PORT_KEY --v2-signing-enabled true --v3-signing-enabled true --out "$W/candidate.apk" "$W/unsigned.apk" &&
qa apk "$W/candidate.apk" "$J" && sha256sum "$W/candidate.apk"
```

For this manual route separately verify the step 4 manifest fields using trusted `aapt2 dump badging`, `aapt2 dump xmltree --file AndroidManifest.xml` or a binary AXML reader. `qa apk` alone does not check them.

## License

Copyright © 2026 chenqirui51200. This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. This does not relicense your game.
