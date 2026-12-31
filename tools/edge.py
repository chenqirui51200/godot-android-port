"""Offline regressions for the import gate and input hints."""

import subprocess, sys, tempfile, json
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "godot-android-port/scripts"
if len(sys.argv) > 1:
    D = Path(sys.argv[1]).resolve() / "scripts"
sys.path.insert(0, str(D))
from triage import scan

assert __debug__
results = {}
base = 'config_version=5\n[application]\nconfig/features=PackedStringArray("4.8")\nrun/main_scene="res://main.tscn"\n'
scene = '[gd_scene format=3]\n[node name="main" type="Node"]\n'


def case(key, want="REVIEW", gd="", cfg=base, extra=None, sc=scene):
    with tempfile.TemporaryDirectory() as td:
        s = Path(td)
        for n, v in {"project.godot": cfg, "main.tscn": sc, "main.gd": gd, **(extra or {})}.items():
            p = s / n
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_text(v)
        a = scan(s)
        results[key] = a["status"] == want if isinstance(want, str) else bool(want(a))


case("config-version", cfg=base.replace("version=5", "version=4"))
case("managed-escape", cfg=base.replace('"4.8"', '"4.8", "C\\u0023"'))
case("binary-scene", cfg=base.replace("main.tscn", "a.scn"), extra={"a.scn": "binary fixture"})
case("text-embedded-script", sc=scene + 'script/source = "extends Node"')
case("binary-config", extra={"project.binary": "dummy"})
case("custom override", cfg=base + 'config/project_settings_override="res://other.cfg"')
case(
    "dot-folder",
    cfg=base.replace("main.tscn", ".hidden/main.tscn"),
    extra={".hidden/main.tscn": scene},
)
case("icon-uid", cfg=base + 'config/icon="uid://missing"')
case("missing load", gd='var x = load("res://lost.tres")')
case("scene switch", gd='get_tree().change_scene_to_file("res://next.tscn")')
case("missing threaded", gd='ResourceLoader.load_threaded_request("res://bad.png")')
case(
    "multiline preload",
    "STATIC_ONLY",
    gd='const x = preload(\n    "res://ok.tres"\n)',
    extra={"ok.tres": ""},
)
case(
    "multiline raw",
    lambda a: a["required_raw"] == ["items.dat"],
    gd='FileAccess.open(\n  "res://items.dat", 1)',
    extra={"items.dat": "v"},
)
case("case collision", extra={"Icon.svg": "", "icon.svg": ""})
case("import sidecar", extra={"pic.png.import": '[remap]\nimporter="texture"'})
case("confidential", "STOP", extra={"private.pkcs12": ""})
case("keystore props", "STOP", extra={"keystore.properties": ""})
case("credential backup", "STOP", extra={"release.jks.bak": ""})
case(
    "absolute import",
    extra={"x.png": "", "x.png.import": '[deps]\nsource_file="/tmp/from-outside.png"'},
)
case(
    "hard key",
    lambda a: a["input"]["touch_mapping"].startswith("keyboard_only"),
    gd="if Input.is_physical_key_pressed(KEY_A): pass",
)
case("is_action", lambda a: "ok" in a["input"]["action_refs"], gd='if e.is_action(&"ok"): pass')
case(
    "triple strings",
    lambda a: "TouchScreenButton" not in a["input"]["event_types"],
    gd='var text = """\nTouchScreenButton\n"""',
)
case(
    "comment in input",
    lambda a: not a["input"]["event_types"],
    cfg=base + '[input]\nfire={"events":[]} ; InputEventScreenTouch',
)
case(
    "gdignored touch",
    lambda a: not a["input"]["event_types"],
    extra={"test/.gdignore": "", "test/sample.gd": "var b=TouchScreenButton.new()"},
)
case(
    "direct cfg read",
    lambda a: a["required_raw"] == ["levels.dat"],
    gd='var cfg = ConfigFile.new()\ncfg.load("res://levels.dat")',
    extra={"levels.dat": "a"},
)
case(
    "image read",
    lambda a: a["required_raw"] == ["art.png"],
    gd='Image.load_from_file("res://art.png")',
    extra={"art.png": "image"},
)
case("dynamic resource hints", lambda a: a.get("resource_calls"), gd="ResourceLoader.load(path)")
case("unrelated method", "STATIC_ONLY", gd='worker.load("not a Godot path")')
case("user cfg", "STATIC_ONLY", gd='var cfg = ConfigFile.new()\ncfg.load("user://settings.cfg")')
case("relative load", "STATIC_ONLY", gd='var a=load("foo.tres")', extra={"foo.tres": "foo"})
case("hidden docs", "STATIC_ONLY", extra={".github/docs/guide.md": "ok"})
case("automatic flags", "STATIC_ONLY", gd='print("load(abc) # ok")')
case(
    "ignored clip",
    gd='get_tree().change_scene_to_file("res://levels/2.tscn")',
    extra={"levels/2.tscn": scene, "levels/.gdignore": ""},
)
case("duplicate normalized", extra={"Hi.TXT": "a", "hi.txt": "b"})
for text, ok in [
    ("PORT_FAIL: missing", False),
    ("PORT_FAILURE", True),
    ("TEST_FAIL", False),
    ("ERROR: simulated", True),
    ("SCRIPT ERROR: error", False),
    ("    ERROR: failed\n  at: 1", False),
]:
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "log"
        f.write_text(text)
        p = subprocess.run([sys.executable, "-IB", D / "qa.py", "stdout", f], capture_output=True)
        results["log " + text] = ok == (p.returncode == 0)
case(
    "chain config",
    lambda a: a["required_raw"] == ["levels.cfg"],
    gd='ConfigFile.new().load("res://levels.cfg")',
    extra={"levels.cfg": "x"},
)
case(
    "user override",
    lambda a: a["status"] == "STATIC_ONLY" and a["notes"],
    cfg=base + 'config/project_settings_override="user://override.ini"',
)
case("unsafe override", cfg=base + 'config/project_settings_override="user://../other.cfg"')
case(
    "reserved preset",
    lambda a: bool(a["review"]),
    gd='FileAccess.open("res://export_presets.cfg",1)',
)
failed = [k for k, v in results.items() if not v]
print(json.dumps({"total": len(results), "failed": failed}))
sys.exit(bool(failed))
