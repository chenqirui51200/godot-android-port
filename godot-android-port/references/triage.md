# Review before import

1. Record source revision, license and permitted assets. Check submodules, Git LFS pointers, nested project roots, imported dependencies and external file paths. Do not execute an unknown tool to resolve a missing dependency. Compare the clean checkout with the author's instructions. Work in a private local directory, not a live sync folder.
2. Inspect `project.godot` and confirm that the main scene and each autoload resolve to actual files. A text scene UID comes from its header; scripts can use `.uid` sidecars. Missing cache entries alone are not a reason to regenerate IDs or edit the original. Binary scenes, generated settings, feature overrides and indirect imports can evade text scans. Check `@tool`, inline scripts, plugin entry points, network calls, file writes and process execution manually. Review before any import even with a clean report.
3. STOP: linked or sensitive files, private keys, archives or unsafe entries. Obtain a reviewed clean copy; never delete the original. REVIEW: incompatible version, native code, managed project, existing presets, addons, tools, unresolved paths. Inspect enabled vs dormant plugins and preserve non-Android presets. Keep these out of automatic builds. A `STATIC_ONLY` result means none of the implemented checks found a blocker, not that the project has passed runtime tests.

## Raw runtime data

List every path read by FileAccess and enumerated by DirAccess. Also review wrappers, multiline calls, `load`, `preload`, `ResourceLoader`, localization catalogs and procedural file names. The scanner is conservative, not a GDScript interpreter. For each item record caller, source path, runtime path, required or optional, handling and verification.

- For a literal read of `res://maps/intro.dat`, review its contents and declare `--raw maps/intro.dat`. Use project-relative exact paths, forward slashes and matching case. No wildcards, commas, spaces, links or traversal. Prefer a manual route for unsupported paths. Never include credentials. Check there are no similarly named private assets.
- If code loops over `res://maps/` resolve the complete set first. Declare every approved file separately plus `--review-dynamic`. This flag records a human decision, not automatic proof of completeness. If runtime choices remain unknown, stop and design a project-specific check. Do not invent a dummy path to unlock the build.
- `user://` belongs to the app. Test new saves, reading and resume on a separate test package. Never package a user's data. Runtime downloads, imported textures and remapped resources require dedicated load tests instead of a raw-file hash. If a literal raw read was misclassified, investigate in the manual branch rather than hiding it.
- Both unsigned and signed template APKs must contain each declared `assets/<path>` with its original SHA-256. Missing or altered bytes block verification. This does not inspect an embedded PCK or prove all game levels load. Compare actual asset names against an approved inventory as well. Rebuild using a fresh W after changing a filter; do not edit a signed APK.

## Additional preflight limits

Check unresolved text scene references, static preloads, platform-specific main overrides, nested roots and Git LFS placeholders. The scanner masks ordinary comments and single-line strings; multiline GDScript strings, generated resources, runtime `load` and platform options still require manual review. Review `config_hints` alongside effective project settings. Check case, remaps and `.gdignore`. Missing configuration stops the scan.

## Reading this report

- `required_raw`: common literal FileAccess, ConfigFile and image reads, including some simple constants. Review plain `.cfg` files for secrets before declaring them. Never export editor credentials, presets or app-local saves. Paths under `.gdignore` are not usable. A missing original, binary scene/resource, custom import hook, or mismatched import sidecar requires manual review.
- `dynamic`: unresolved raw reads. `resource_calls`: indirect resource loads or scene changes. These last hints are not a request to include compiled resources as raw files. Trace each route to its possible destinations and test each level. Static scanning cannot follow arbitrary wrappers or variable reassignment.
- An app-local `user://override.ini` is distinct from an external override file. Test both a clean install and relaunch after a settings change; an active renderer can differ from `project.godot`. Inspect any surviving user data before planning an upgrade.
