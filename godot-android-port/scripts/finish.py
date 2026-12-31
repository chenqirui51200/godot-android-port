import os, json, subprocess as sp, sys, tempfile, secrets
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime as t
from runtime import check, digest, write_json
from package_audit import inspect_apk
import hashlib, zipfile, struct
from handoff import save

os.umask(0o077)
check(__debug__, "do not use -O")
if len(sys.argv) < 3:
    raise SystemExit("W --test | W KEYSTORE ALIAS [approved-policy.json]")
w = Path(sys.argv[1]).resolve()
u = w / "unsigned.apk"
apk = w / "candidate.apk"
check(not u.is_symlink() and not (w / "build-state.json").is_symlink(), "linked input")
if not w.is_dir():
    raise SystemExit("missing work directory")
try:
    with t.locked(w), tempfile.TemporaryDirectory(dir=w, prefix=".checking-") as private:
        r = json.loads((w / "build-state.json").read_text())
        check(
            r["phase"] == "unsigned" and digest(u) == r["sha256"] and r["runtime"] == t.REV,
            "stale unsigned input",
        )
        check(not apk.exists() and not apk.is_symlink(), "candidate exists")
        check(
            r.get("skill") == "0.9.7" and r.get("passed") == ["import", "start", "export"],
            "incomplete build",
        )
        check(
            r.get("assertions") == ("markers_observed" if r.get("expected") else "untested"),
            "assertions incomplete",
        )
        check(
            not any(
                (w / n).exists() or (w / n).is_symlink()
                for n in ("verification.json", "verification.pending")
            ),
            "already verified or interrupted",
        )
        for name in ("inputs.json", "WORKLOG.md", "HANDOFF.md"):
            check(not (w / name).is_symlink(), "linked evidence file")
        check(digest(w / "inputs.json") == r["input_manifest"], "input manifest changed")
        for stage in r["passed"]:
            for suffix in (".log", ".stderr.log"):
                n = stage + suffix
                check(
                    not (w / n).is_symlink() and digest(w / n) == r["logs"][n], "log changed: " + n
                )
        check(r.get("exit_codes") == {k: 0 for k in r["passed"]}, "incomplete phase exits")
        check(r.get("assets_checked") == len(r["assets"]), "incomplete asset count")
        check(
            not r.get("missing")
            and set(r["expected"])
            <= set((w / "start.log").read_text(errors="replace").splitlines()),
            "incomplete assertion log",
        )
        originals = json.loads((w / "inputs.json").read_text())
        check(
            all(originals.get(k) == v for k, v in r["assets"].items()),
            "incomplete raw source manifest",
        )
        for name in r["passed"]:
            for kind, suffix in [("stdout", ".log"), ("stderr", ".stderr.log")]:
                sp.run(
                    [sys.executable, "-IB", t.HERE / "qa.py", kind, w / (name + suffix)],
                    check=True,
                    timeout=60,
                )

        def evidence():
            seal = w / "build-seal.json"
            check(
                not seal.is_symlink()
                and json.loads(seal.read_text())
                == {"state_sha256": digest(w / "build-state.json")},
                "build record changed",
            )
            check(
                r == json.loads((w / "build-state.json").read_text()), "state changed during finish"
            )
            t.unchanged(w, r, originals)
            path = w / "package-audit.json"
            check(
                not path.is_symlink() and digest(path) == r["package_audit"],
                "package audit changed",
            )
            check(
                not u.is_symlink() and digest(u) == r["sha256"],
                "unsigned input changed during verification",
            )
            for n in (
                stage + suffix for stage in r["passed"] for suffix in (".log", ".stderr.log")
            ):
                check(
                    not (w / n).is_symlink() and digest(w / n) == r["logs"][n], "log changed: " + n
                )

        evidence()
        t.doctor()
        test = sys.argv[2:] == ["--test"]
        policy = None
        final = apk
        apk = Path(private) / "checking.apk"
        if not test:
            check(len(sys.argv) in (4, 5), "W --test | W KEYSTORE ALIAS [approved-policy.json]")
            if len(sys.argv) == 5:
                policy = json.loads(Path(sys.argv[4]).read_text())
                check(
                    set(policy)
                    == {
                        "package",
                        "signer_sha256",
                        "permissions",
                        "min_sdk",
                        "target_sdk",
                        "orientation",
                    },
                    "invalid policy fields",
                )
                check(
                    policy["package"] == r["package"]
                    and isinstance(policy["permissions"], list)
                    and all(type(x) == str for x in policy["permissions"]),
                    "check expected package/permissions",
                )
                check(
                    type(policy["signer_sha256"]) == str
                    and t.re.fullmatch("[A-Fa-f0-9]{64}", policy["signer_sha256"]),
                    "malformed signer",
                )
                check(
                    type(policy["min_sdk"]) is int
                    and type(policy["target_sdk"]) is int
                    and (type(policy["orientation"]) is int or policy["orientation"] is None),
                    "invalid SDK or orientation type",
                )
        before = inspect_apk(u, r, policy)
        check(
            before == json.loads((w / "package-audit.json").read_text()), "package audit mismatch"
        )
        with tempfile.TemporaryDirectory() as d:
            h = Path(d)
            e = t.env(h)
            if test:
                k = h / "trial2.jks"
                a = "trial2"
                e["PORT_STORE"] = e["PORT_KEY"] = secrets.token_hex(24)
                sp.run(
                    [
                        t.JAVA / "bin/keytool",
                        "-genkeypair",
                        "-keystore",
                        k,
                        "-alias",
                        a,
                        "-keyalg",
                        "RSA",
                        "-keysize",
                        "2048",
                        "-validity",
                        "60",
                        "-dname",
                        "CN=Local Trial",
                        "-storepass:env",
                        "PORT_STORE",
                        "-keypass:env",
                        "PORT_KEY",
                    ],
                    env=e,
                    check=True,
                    timeout=90,
                )
            else:
                k = Path(sys.argv[2]).resolve(strict=True)
                a = sys.argv[3]
                check(
                    not any(k.is_relative_to(d) for d in (w, t.CACHE, Path(r["source"]))),
                    "keep key outside work, source and cache",
                )
                for n in ("PORT_STORE", "PORT_KEY"):
                    e[n] = os.environ[n]
                if policy is not None:
                    der = sp.check_output(
                        [
                            t.JAVA / "bin/keytool",
                            "-exportcert",
                            "-keystore",
                            k,
                            "-alias",
                            a,
                            "-storepass:env",
                            "PORT_STORE",
                        ],
                        env=e,
                        timeout=90,
                    )
                    check(
                        hashlib.sha256(der).hexdigest() == policy["signer_sha256"].lower(),
                        "unexpected signer",
                    )
            evidence()
            sp.run(
                t.SIGN
                + [
                    "sign",
                    "--ks",
                    k,
                    "--ks-key-alias",
                    a,
                    "--ks-pass",
                    "env:PORT_STORE",
                    "--key-pass",
                    "env:PORT_KEY",
                    "--v2-signing-enabled",
                    "true",
                    "--v3-signing-enabled",
                    "true",
                    "--v4-signing-enabled",
                    "false",
                    "--out",
                    apk,
                    u,
                ],
                env=e,
                check=True,
                timeout=180,
            )

        cert = sp.check_output(
            [sys.executable, "-I", t.HERE / "qa.py", "apk", apk, t.JAR], text=True, timeout=180
        ).strip()
        print(cert)
        if policy is not None:
            check(policy["signer_sha256"].lower() == cert.split()[-1].lower(), "unexpected signer")
        signed = inspect_apk(apk, r, policy)
        check(signed == before, "package contents changed during signing")
        signed.pop("payload")
        report = dict(
            test_key=test,
            assets=r["assets"],
            assertions=r["assertions"],
            gameplay="untested",
            policy_review="matched_declared_fields" if policy is not None else "required",
            sha256=digest(apk),
            signature=cert,
            **signed,
            package_audit=r["package_audit"],
            unsigned_sha256=r["sha256"],
            device="untested",
        )
        evidence()
        check(not final.exists() and not final.is_symlink(), "candidate exists")
        apk.rename(final)
        try:
            save(w, r, report)
            write_json(w / "verification.json", report)
        except BaseException:
            final.rename(apk)
            raise
        print("verified", report["sha256"])
except (
    zipfile.BadZipFile,
    struct.error,
    IndexError,
    TypeError,
    OSError,
    ValueError,
    KeyError,
    sp.SubprocessError,
) as exc:
    raise SystemExit("finish stopped: " + str(exc))
