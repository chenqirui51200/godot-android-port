# First run on a new phone

After setup and doctor, review this tiny original project before running it. No network or device installation is needed. Set `D` as in SKILL.md. Use a fresh private parent and retain its path across shell invocations. Do not use the example package ID for distribution.

```sh
set -eu
umask 077
B=$(mktemp -d /var/minis/workspace/gdprobe.XXXXXXXX)
SRC=$B/src W=$B/work
mkdir "$SRC"
printf '%s\n' 'config_version=5' '[application]' 'config/name="Probe"' 'config/features=PackedStringArray("4.8")' 'config/icon="res://icon.svg"' 'run/main_scene="res://main.tscn"' > "$SRC/project.godot"
printf '%s\n' '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="teal"/></svg>' > "$SRC/icon.svg"
printf '%s\n' '[gd_scene format=3]' '[ext_resource type="Script" path="res://probe.gd" id="1"]' '[node name="Probe" type="Node"]' 'script = ExtResource("1")' > "$SRC/main.tscn"
printf '%s\n' '[level]' 'number=17' > "$SRC/levels.cfg"
printf '%s\n' 'extends Node' 'func _ready():' '    var c = ConfigFile.new()' '    if c.load("res://levels.cfg") == OK and c.get_value("level","number") == 17:' '        print("LEVEL_READY")' '    else:' '        print("PORT_FAIL: bad config")' > "$SRC/probe.gd"
printf 'Probe parent: %s\n' "$B"
```

Run `qa inspect "$SRC"` separately. Expect exit 3, empty `stop`, `review` and `dynamic` lists, and only `levels.cfg` in `required_raw`. Stop on any other finding. After reviewing that file, build:

```sh
python3 -I "$D/port.py" build "$SRC" "$W" org.example.gdprobe 1 1.0 --expect LEVEL_READY --raw levels.cfg
```

After exit 0, inspect the logs and package summary:

```sh
python3 -I -c 'import json,sys; a=json.load(open(sys.argv[1])); files=a.pop("payload"); print(a); print(len(files),"payload entries"); print(files.get("assets/levels.cfg","MISSING"))' "$W/package-audit.json"
```

Compare with `sha256sum "$SRC/levels.cfg"`. Expect no requested permissions, a non-debuggable launcher and the requested ID. Review all entries, not just the count. To check the test-key flow use step 4 once, compare SHA-256 and stop. This probe has no interactive scene. A headless marker alone does not prove the file reached the APK or that the APK ran.
