"""Adversarial input is synthetic local data. No network or engine needed."""

import sys, tempfile, json
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "godot-android-port"
if len(sys.argv) > 1:
    root = Path(sys.argv[1]).resolve()
d = root / "scripts"
sys.path.insert(0, str(d))
from triage import scan

assert __debug__
base = """config_version=5
[application]
config/features=PackedStringArray("4.8")
run/main_scene="res://main.tscn"
"""
scene = '[gd_scene format=3 uid="uid://abc123"]\n[node name="Main" type="Node"]\n'
cases = []


def test(name, want, cfg=base, gd="", files=None, sc=scene):
    with tempfile.TemporaryDirectory() as temp:
        p = Path(temp)
        files = dict(files or {})
        files.update({"project.godot": cfg, "main.tscn": sc, "app.gd": gd})
        for k, v in files.items():
            f = p / k
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_text(v)
        result = scan(p)
        code = result["status"]
        actual = code
        if want == "RAW":
            actual = (
                "RAW" if result["required_raw"] == ["rules.dat"] and not result["dynamic"] else code
            )
        if want == "DYNAMIC":
            actual = "DYNAMIC" if result["dynamic"] else code
        if want == "INPUT":
            actual = (
                "INPUT" if set(result["input"]["action_refs"]) == {"a", "b", "c", "d"} else code
            )
        cases.append([name, want, actual])
        assert all((p / k).read_text() == v for k, v in files.items())


A = "STATIC_ONLY"
R = "REVIEW"
S = "STOP"
raw = {"rules.dat": "abc"}
test("normal", A)
test("uid", A, base.replace("res://main.tscn", "uid://abc123"))
test("missing main", R, base.replace("main.tscn", "404.tscn"))
test("missing autoload", R, base + '[autoload]\nData="*res://404.gd"')
test(
    "scene-dependency", R, sc=scene + '[ext_resource type="Script" path="res://missing.gd" id="1"]'
)
test("missing preload", R, gd='const TEX = preload("res://missing.png")')
test("4.7", R, base.replace("4.8", "4.7"))
test("comment 4.8", R, base.replace('"4.8")', '"4.7") ; "4.8"'))
test("malformed features", R, base.replace('"4.8"', '"4.8", invalid'))
test("ambiguous version", R, base.replace('"4.8"', '"4.8", "4.7"'))
test("custom main", R, base + 'run/main_scene.mobile="res://other.tscn"')
test("C#", R, base.replace('"4.8"', '"4.8", "C#"'))
test("nested project", R, files={"sub/project.godot": base})
test(
    "git lfs pointer",
    R,
    files={
        "data.bin": "version https://git-lfs.github.com/spec/v1\noid sha256:"
        + "a" * 64
        + "\nsize 4000\n"
    },
)
test(
    "gdignore main",
    R,
    base.replace("main.tscn", "hidden/level.tscn"),
    files={"hidden/.gdignore": "", "hidden/level.tscn": scene},
)
test("tool", R, gd="@tool\nextends Node")
test("plugin", R, files={"addons/test/plugin.cfg": ""})
test("presets", R, files={"export_presets.cfg": "[preset.0]"})
test("private dir", S, files={"secrets/x.txt": "example"})
test("secret fixture", S, files={"test.JKS": ""})
test("literal raw", "RAW", gd='FileAccess.get_file_as_bytes("res://rules.dat")', files=raw)
test("ambiguous path", "DYNAMIC", gd='FileAccess.open("res://" + name, 1)')
test("split line", "DYNAMIC", gd="FileAccess.open(\n  p, 1)")
test("no false positives", A, gd='print("FileAccess.open(foo)") # FileAccess.open(bar)')
test("user data", A, gd='FileAccess.open("user://save", 1)')
test("ignore example comment", A, gd="var x = 0 # FileAccess.open(foo)")
test("vector", "INPUT", gd='Input.get_vector("a", "b", "c", "d")')
test("import references", A, sc=scene + '[ext_resource type="Script" path="res://app.gd" id="1"]')
print(
    json.dumps(
        {"count": len(cases), "failures": [c for c in cases if c[1] != c[2]], "cases": cases},
        indent=1,
    )
)
sys.exit(int(any(w != a for _, w, a in cases)))
