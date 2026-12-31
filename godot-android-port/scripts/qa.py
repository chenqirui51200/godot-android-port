import sys, re, json, subprocess as sp, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from triage import scan, PRIVATE

if len(sys.argv) < 3:
    raise SystemExit("inspect SRC | stdout/stderr/log FILE | apk APK JAR")
mode, p, *arg = sys.argv[1:]
p = Path(p).resolve()


def need(ok, msg):
    if not ok:
        raise SystemExit(msg)


if mode == "inspect":
    try:
        result = scan(p)
    except (OSError, ValueError) as e:
        print("triage:", json.dumps(dict(status="STOP", stop=[str(e)]), ensure_ascii=False))
        raise SystemExit(2)
    print("input_audit:", json.dumps(result.pop("input"), ensure_ascii=False))
    print("triage:", json.dumps(result, ensure_ascii=False))
    if result["status"] != "STATIC_ONLY":
        raise SystemExit(2 if result["stop"] else 3)
elif mode in ("log", "stdout", "stderr"):
    # In mixed logs, unknown ERROR lines require review, not silent acceptance.
    serious = re.compile(
        r"SCRIPT ERROR|Parse Error|libc\.musl|calling init: /(?:usr/)?lib/|Segmentation fault|corrupted size"
    )
    engine = re.compile(
        r"^ERROR:\s*(?:Failed|Cannot|Could not|Unable|Condition |Invalid|No |Error |Resource |Class |Method |Node |Attempt |Script |File |Parameter |FATAL)",
        re.I,
    )
    bad = []
    review = []
    lines = p.read_text(errors="replace").splitlines()
    for i, line in enumerate(lines):
        error = line.lstrip().startswith("ERROR:")
        trace = i + 1 < len(lines) and lines[i + 1].lstrip().startswith(("at:", "at "))
        if (
            re.match(r"^\s*(?:TEST_FAIL|PORT_FAIL)(?:\s|:|$)", line)
            or serious.search(line)
            or (
                error
                and (mode == "stderr" or (mode == "log" and engine.match(line.lstrip())) or trace)
            )
        ):
            bad.append(i + 1)
        elif error:
            review.append(i + 1)
    if review:
        print(f"需人工复核 {p.name} 普通输出或不明确 ERROR 行：{review[:20]}", file=sys.stderr)
    need(
        not bad,
        f"检查失败：{p.name} 行 {bad[:20]}：" + (repr(lines[bad[0] - 1][:240]) if bad else ""),
    )
elif mode == "apk":
    with zipfile.ZipFile(p) as z:
        names = set(z.namelist())
        need(len(names) == len(z.infolist()) and z.testzip() is None, "ZIP/CRC")
        need(
            {"AndroidManifest.xml", "classes.dex", "lib/arm64-v8a/libgodot_android.so"} <= names,
            "APK layout",
        )
        need(
            {n.split("/")[1] for n in names if n.startswith("lib/") and n.endswith(".so")}
            == {"arm64-v8a"},
            "ABI",
        )
        need(
            any(
                n.startswith("assets/") and n.endswith(("project.binary", ".pck", "project.godot"))
                for n in names
            ),
            "payload",
        )
        need(
            not any(
                PRIVATE.search(n)
                or n.lower().endswith(
                    (".jks", ".keystore", ".p12", "export_credentials.cfg", ".env")
                )
                for n in names
            ),
            "private files",
        )
    t = sp.check_output(
        ["/usr/bin/java", "-jar", arg[0], "verify", "--verbose", "--print-certs", str(p)],
        text=True,
        env={"PATH": "/usr/bin:/bin", "LANG": "C"},
    )
    for v in ("v2", "v3"):
        need(re.search("Verified using " + v + " scheme .*: true", t), v)
    cert = re.findall(r"(?m)^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})", t)
    need(len(cert) == 1, "signer")
    print("ZIP ABI v2 v3 OK, cert SHA256:", cert[0])
else:
    raise SystemExit("inspect | log | apk")
