import argparse, shutil, json, subprocess as sp, sys, os, re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime as t
from triage import scan, plan, verify_assets
from handoff import save
from runtime import check, snapshot
from package_audit import inspect_apk
import zipfile, struct


def qa(mode, p):
    sp.run([sys.executable, "-I", str(t.HERE / "qa.py"), mode, str(p)], check=True)


def build(source, out, app, code, version, raw, review_dynamic, expect):
    check(str(out).strip() and not Path(out).is_symlink(), "invalid or linked work directory")
    s = Path(source).resolve(strict=True)
    w = Path(out).resolve()
    check(not w.exists() and not w.is_relative_to(s), "new external work directory required")
    check(
        re.fullmatch("[a-z][a-z0-9_]*(?:[.][a-z][a-z0-9_]*)+", app)
        and 0 < int(code) <= 2100000000
        and code == str(int(code))
        and re.fullmatch("[0-9A-Za-z.+_-]+", version),
        "package/version",
    )
    check(
        not t.CACHE.is_relative_to(w)
        and not w.is_relative_to(t.CACHE)
        and not s.is_relative_to(t.CACHE)
        and not t.CACHE.is_relative_to(s),
        "cache must be separate",
    )
    audit = scan(s)
    assets = plan(s, audit, raw, review_dynamic)
    check(all(re.fullmatch("[A-Za-z0-9_.:-]{1,96}", m) for m in expect), "invalid --expect marker")
    check(not (s / "export_presets.cfg").exists(), "existing presets: manual route")
    before = snapshot(s)
    check(
        not any(
            re.search(
                r"(?i)(?:[.](?:pem|key|pfx|apk|aab|zip)|[.]env.*|credentials.*|secrets.*)$", x
            )
            for x in before
        ),
        "review private files",
    )
    tools = t.doctor()
    w.mkdir(parents=True)
    p = w / "project"
    h = w / "home"
    p.mkdir()
    report = dict(
        package=app,
        code=code,
        version=version,
        device="untested",
        runtime=t.REV,
        skill="0.9.7",
        source=str(s),
        resource_calls=audit["resource_calls"],
        review_dynamic=review_dynamic,
        tools=tools,
        input=audit["input"],
        assets=assets,
        dynamic=audit["dynamic"],
        expected=expect,
        assertions="pending" if expect else "untested",
        gameplay="untested",
        touch_mapping_verified=False,
        passed=[],
    )

    def state(n):
        report["phase"] = n
        t.write_json(w / "build-state.json", report)
        save(w, report)

    state("stage")
    t.write_json(w / "inputs.json", before)
    for f in before:
        dst = p / f
        dst.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(s / f, dst)
    check(before == snapshot(p), "stage mismatch")
    t.configure(h)
    (p / "export_presets.cfg").write_text(f"""[preset.0]
name="Android"
platform="Android"
runnable=true
export_filter="all_resources"
advanced_options=false
include_filter={json.dumps(','.join(assets),ensure_ascii=False)}
exclude_filter=""
export_path=""
script_export_mode=2
[preset.0.options]
custom_template/release={json.dumps(str(t.TEMPLATE))}
gradle_build/use_gradle_build=false
architectures/arm64-v8a=true
architectures/armeabi-v7a=false
architectures/x86=false
architectures/x86_64=false
package/unique_name="{app}"
package/signed=false
version/code={code}
version/name="{version}"
""")
    report["preset"] = t.digest(p / "export_presets.cfg")
    apk = w / "unsigned.apk"
    for name, args in [
        ("import", ["--editor", "--import"]),
        ("start", ["--quit-after", "90"]),
        ("export", ["--export-release", "Android", str(apk)]),
    ]:
        state(name)
        log = w / (name + ".log")
        err = w / (name + ".stderr.log")
        print(f"[{name}] {log} | {err}", flush=True)
        with log.open("xb") as f, err.open("xb") as e:
            result = sp.run(
                t.godot(p, *args),
                cwd=p,
                env=dict(t.env(h), LD_DEBUG="libs"),
                stdout=f,
                stderr=e,
                timeout=420,
            )
        report.setdefault("exit_codes", {})[name] = result.returncode
        report.setdefault("logs", {}).update({f.name: t.digest(f) for f in (log, err)})
        state(name)
        qa("stderr", err)
        qa("stdout", log)
        result.check_returncode()
        lines = log.read_text(errors="replace").splitlines()
        warnings = [i for i, l in enumerate(lines, 1) if l.lstrip().startswith("ERROR:")]
        if warnings:
            report.setdefault("review_lines", {})[name] = warnings[:30]
        if name == "start" and expect:
            missing = sorted(set(expect) - set(lines))
            report["assertions"] = "failed" if missing else "markers_observed"
            report["missing"] = missing
            state(name)
            check(not missing, "missing start markers: " + repr(missing))
        if name == "export":
            state("assets")
            verify_assets(apk, assets)
            inspection = inspect_apk(apk, report)
            t.write_json(w / "package-audit.json", inspection)
            report["package_audit"] = t.digest(w / "package-audit.json")
            report["assets_checked"] = len(assets)
        report["passed"].append(name)
    report["input_manifest"] = t.digest(w / "inputs.json")
    report["stage_snapshot"] = snapshot(p)
    t.unchanged(w, report, before)
    report["sha256"] = t.digest(apk)
    state("unsigned")
    t.write_json(w / "build-seal.json", dict(state_sha256=t.digest(w / "build-state.json")))
    print(apk)


os.umask(0o077)
if len(sys.argv) < 2:
    raise SystemExit("setup | doctor | build")
cmd, *a = sys.argv[1:]
if cmd == "setup" and a in ([], ["--offline"]):
    print(t.setup(a == ["--offline"]))
elif cmd == "doctor":
    print(t.doctor())
elif cmd == "build":
    parser = argparse.ArgumentParser()
    for key in ("source", "out", "app", "code", "version"):
        parser.add_argument(key)
    parser.add_argument("--raw", action="append", default=[])
    parser.add_argument("--review-dynamic", action="store_true")
    parser.add_argument("--expect", action="append", default=[])
    args = parser.parse_args(a)
    try:
        build(**vars(args))
    except (
        zipfile.BadZipFile,
        struct.error,
        KeyError,
        IndexError,
        TypeError,
        OSError,
        ValueError,
        sp.SubprocessError,
    ) as error:
        raise SystemExit("build stopped: " + str(error))
else:
    raise SystemExit("setup [--offline] | doctor | build SRC NEW_DIR ID CODE VERSION")
