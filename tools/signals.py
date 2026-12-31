import sys, tempfile
from pathlib import Path

r = None
d = Path(__file__).resolve().parents[1] / "godot-android-port/scripts"
sys.path.insert(0, str(d))
from triage import scan

cases = {}


def ck(name, result):
    cases[name] = bool(result)


with tempfile.TemporaryDirectory(dir=r) as td:
    p = Path(td)
    s = p / "src"
    s.mkdir()
    g = s / "g.gd"
    sc = s / "main.tscn"
    c = s / "project.godot"
    cfg = '[application]\nconfig/features=PackedStringArray("4.8")\nrun/main_scene="res://main.tscn"\n'
    c.write_text(cfg)
    sc.write_text('[gd_scene format=3]\n[node name="Main" type="Node"]\n')
    for n, v in [
        ("icon", 'config/icon="res://bad.svg"'),
        ("app_variant", 'run/main_scene.android="res://lost.tscn"'),
        (
            "plugin_override",
            '[editor_plugins]\nenabled.android=PackedStringArray("res://plug.cfg")',
        ),
        ("autoload_invalid", '[autoload]\nMissing="*res://x.gd"'),
        ("autoload_wrong_type", '[autoload]\nWrong="*res://readme.txt"'),
    ]:
        c.write_text(cfg + v + "\n")
        (s / "readme.txt").write_text("text")
        ck(n, scan(s)["status"] == "REVIEW")
    c.write_text(cfg)
    for name, v, cond in [
        (
            "trailing_touch_comment",
            "var x=0 # InputEventScreenTouch",
            lambda i: "InputEventScreenTouch" not in i["event_types"],
        ),
        (
            "quoted_event",
            'print("TouchScreenButton")',
            lambda i: "TouchScreenButton" not in i["event_types"],
        ),
        (
            "raw_strength",
            'Input.get_action_raw_strength(&"forward")',
            lambda i: "forward" in i["action_refs"],
        ),
        (
            "isolated_touch",
            "var b=TouchScreenButton.new()",
            lambda i: "TouchScreenButton" in i["event_types"],
        ),
        (
            "custom_wrapper",
            'print(\'Input.get_axis("left","right")\')',
            lambda i: not i["action_refs"],
        ),
        ("comment_key", 'var x=1 # Input.action_press("go")', lambda i: not i["action_refs"]),
    ]:
        g.write_text(v)
        ck(name, cond(scan(s)["input"]))
    for n, v in [
        ("raw_hash", 'FileAccess.get_sha256("res://gone.dat")'),
        ("raw_time", 'FileAccess.get_modified_time("res://gone.dat")'),
        ("raw_size", 'FileAccess.get_size("res://gone.dat")'),
    ]:
        g.write_text(v)
        a = scan(s)
        ck(n, a["status"] == "REVIEW" and bool(a["review"]))
    g.write_text("extends Node")
    c.write_text(cfg)
    for name in [".env.local", "backup.jks", "x.keystore", "test.p12"]:
        f = s / name
        f.write_text("test")
        ck(name, scan(s)["status"] == "STOP")
        f.unlink()
assert __debug__ and all(cases.values()), cases
print("signals OK", len(cases))
