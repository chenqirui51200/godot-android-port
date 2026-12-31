"""Run from a trusted checkout. Pass --pack DIR to also build the release."""

from pathlib import Path
import ast, hashlib, json, re, subprocess, sys, tempfile, zipfile

if not __debug__:
    raise SystemExit("Run without -O")
root = Path(__file__).resolve().parents[1] / "godot-android-port"
files = ["SKILL.md"] + [
    "scripts/" + f
    for f in ("finish.py", "input_audit.py", "port.py", "qa.py", "runtime.py", "toolchain.json")
]
files += [
    "scripts/package_audit.py",
    "scripts/reads.py",
    "scripts/triage.py",
    "scripts/handoff.py",
    "references/first-run.md",
    "references/triage.md",
    "references/gameplay.md",
    "references/diagnostics.md",
    "references/acceptance.md",
]
for name in files:
    f = root / name
    assert f.is_file() and not f.is_symlink(), name
    if f.suffix == ".py":
        ast.parse(f.read_text())
header = (root / "SKILL.md").read_text().split("---", 2)[1]
meta = dict(line.split(": ", 1) for line in header.splitlines() if line.strip())
assert meta["name"] == root.name and len(meta["description"]) <= 300
assert len(meta["triggers"]) <= 50 and re.fullmatch(r"0\.9\.\d+", meta["version"])
lock = json.loads((root / "scripts/toolchain.json").read_text())
assert len(lock) == 23
for name, entry in lock.items():
    assert Path(name).name == name and entry["url"].startswith("https://")
    assert re.fullmatch("[a-f0-9]{64}", entry["sha256"])


def qa(mode, path, ok=True):
    cmd = [sys.executable, "-IB", root / "scripts/qa.py", mode, path]
    p = subprocess.run(cmd, text=True, capture_output=True)
    assert (p.returncode == 0) == ok, (mode, p.stdout, p.stderr)
    assert "Traceback" not in p.stderr, p.stderr
    return p.stdout


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    cfg = d / "project.godot"
    cfg.write_text("""[application]
config/features=PackedStringArray("4.8")
[input]
jump={
"events": [Object(InputEventKey,"keycode":32)]
}
fire={"events":[Object(InputEventKey)]}
[display]
window/size=1
""")
    (d / "main.tscn").write_text('[gd_scene format=3]\n[node name="Main" type="Node"]\n')
    cfg.write_text(
        cfg.read_text().replace("[application]", '[application]\nrun/main_scene="res://main.tscn"')
    )

    def inspect():
        return json.loads(qa("inspect", d).split("input_audit: ")[1].splitlines()[0])

    info = inspect()
    assert [a["name"] for a in info["actions"]] == ["jump", "fire"]
    assert info["touch_mapping"].startswith("keyboard_only")
    (d / "game.tscn").write_text('[node name="A" type="TouchScreenButton"]\naction = "jump"\n')
    info = inspect()
    assert info["touch_buttons"] == ["jump"] and not info["touch_mapping_verified"]
    assert info["touch_mapping"] == "touch_mapping_declared"
    orig = cfg.read_text()
    for variant in [
        orig.replace("main.tscn", "missing.tscn"),
        orig.replace('"4.8"', '"4.8", "C#"'),
        orig.replace('"4.8")', '"4.7") ; "4.8"'),
        orig + '[autoload]\nBad="*res://missing.gd"\n',
    ]:
        cfg.write_text(variant)
        qa("inspect", d, False)
    cfg.write_text(orig)
    for name, body in [
        ("export_presets.cfg", ""),
        ("test.gd", "@tool\nextends Node"),
        ("test.gd", 'FileAccess.open("res://rules.dat",1)'),
        ("test.jks", ""),
    ]:
        f = d / name
        f.write_text(body)
        qa("inspect", d, False)
        f.unlink()
    (d / "a.gd").write_text('Input.get_vector("left","right","up","down")')
    assert "left" in inspect()["action_refs"]
    cfg.write_text(orig.replace("4.8", "4.7"))
    qa("inspect", d, False)
    log = d / "run.log"
    log.write_text("ERROR: simulated game log line, app itself is healthy\n")
    qa("stdout", log)
    qa("stderr", log, False)
    log.write_text("ERROR: Failed to load bonus level (simulated tutorial)")
    qa("stdout", log)
    qa("stderr", log, False)
    log.write_text("TEST_FAIL: missing target")
    qa("stdout", log, False)
    for err in [
        "SCRIPT ERROR: Parse Error",
        "ERROR: Failed to load resource",
        "ERROR: custom\n    at: main",
        "Segmentation fault",
        "libc.musl",
    ]:
        log.write_text(err)
        qa("log", log, False)
print("OK: metadata, scripts, lock, input, version and logs")
if len(sys.argv) > 1:
    assert sys.argv[1] == "--pack" and len(sys.argv) == 3
    dest = Path(sys.argv[2])
    dest.mkdir(parents=True, exist_ok=True)
    package = dest / (root.name + "-" + meta["version"] + ".zip")
    with zipfile.ZipFile(package, "w") as z:
        for name in files:
            z.writestr(zipfile.ZipInfo(name), (root / name).read_bytes(), zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(package) as z:
        assert z.testzip() is None and z.namelist() == files
        assert all(z.read(n) == (root / n).read_bytes() for n in files)
    checksum = hashlib.sha256(package.read_bytes()).hexdigest() + "  " + package.name + "\n"
    (dest / "SHA256SUMS").write_text(checksum)
    print(checksum)
