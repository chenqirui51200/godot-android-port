"""Pinned Godot/ARM64 template toolchain. No chroot, shell eval or dpkg scripts."""

from pathlib import Path
import os, json, re, hashlib, tempfile, shutil, subprocess as sp
import platform, zipfile, tarfile, io, fcntl, contextlib, shlex

HERE = Path(__file__).resolve().parent
CACHE = Path(os.getenv("GODOT_PORT_CACHE", "/var/minis/shared/godot-cache")).expanduser().resolve()
LOCK = json.loads((HERE / "toolchain.json").read_text())
REV = hashlib.sha256(json.dumps(LOCK, sort_keys=True).encode()).hexdigest()[:12]
ROOT = CACHE / ("4.8-" + REV)
TEMPLATE = ROOT / "release.apk"
EDITOR = ROOT / "godot"
LIB = ROOT / "lib"
LOADER = LIB / "ld-linux-aarch64.so.1"
JAR = ROOT / "apksigner.jar"
SDK = ROOT / "sdk"
JAVA = Path("/usr/lib/jvm/java-17-openjdk")
SIGN = [str(JAVA / "bin/java"), "-jar", str(JAR)]


def check(cond, why):
    if not cond:
        raise ValueError(why)


def digest(p, name="sha256"):
    h = hashlib.new(name)
    with Path(p).open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def write_json(path, obj):
    temp = path.with_suffix(".pending")
    with temp.open("x", encoding="utf-8") as f:
        f.write(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    temp.replace(path)


@contextlib.contextmanager
def locked(base):
    base.mkdir(parents=True, exist_ok=True)
    check(not (base / ".lock").is_symlink(), "linked lock")
    with (base / ".lock").open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("已有进程占用 " + str(base))
        yield


def env(home):
    home.mkdir(parents=True, exist_ok=True)
    return dict(
        PATH="/usr/local/bin:/usr/bin:/bin",
        LANG="C.UTF-8",
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / "config"),
        XDG_DATA_HOME=str(home / "data"),
        XDG_CACHE_HOME=str(home / "cache"),
        GODOT_SILENCE_ROOT_WARNING="1",
    )


def godot(project, *args):
    return [
        str(LOADER),
        "--inhibit-cache",
        "--library-path",
        str(LIB),
        str(EDITOR),
        "--headless",
        "--path",
        str(project),
        *args,
    ]


def host():
    check(platform.machine() == "aarch64", "仅 ARM64 Linux")
    for x in ("python3", "rg", "adb"):
        check(shutil.which(x), f"缺少 {x}，见 SKILL.md §2")
    check(
        (JAVA / "bin/keytool").is_file() and (JAVA / "bin/java").is_file(),
        "需要 Alpine openjdk17-jdk",
    )
    check(Path("/usr/bin/adb").is_file(), "需要 Alpine android-tools")


def fetch(name, spec, offline):
    check(not (CACHE / "downloads").is_symlink(), "linked downloads")
    d = CACHE / "downloads"
    d.mkdir(exist_ok=True)
    f = d / name

    def valid(p):
        return (
            p.is_file()
            and not p.is_symlink()
            and digest(p) == spec["sha256"]
            and ("sha512" not in spec or digest(p, "sha512") == spec["sha512"])
        )

    if not valid(f):
        check(not offline, "离线缓存缺失或校验失败：" + name)
        print("下载并校验", name, flush=True)
        part = d / (name + ".part")
        check(not part.is_symlink(), "unsafe download")
        if part.exists():
            part.unlink()
        sp.run(
            [
                "curl",
                "-q",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "-fsSL",
                "--retry",
                "2",
                "--connect-timeout",
                "20",
                "--max-time",
                "900",
                spec["url"],
                "-o",
                str(part),
            ],
            check=True,
        )
        check(valid(part), "下载文件摘要错误：" + name)
        os.replace(part, f)
    return f


def deb(f, tmp):
    members = sp.check_output(["ar", "t", str(f)], text=True).splitlines()
    data = next((n for n in members if n.startswith("data.tar.")), None)
    check(data is not None, "deb 中没有 data.tar")
    raw = sp.check_output(["ar", "p", str(f), data])
    if data.endswith(".zst"):
        raw = sp.check_output(["zstd", "-q", "-d", "-c"], input=raw)
    elif data.endswith(".xz"):
        raw = sp.check_output(["xz", "-d", "-c"], input=raw)
    elif data.endswith(".gz"):
        raw = sp.check_output(["gzip", "-d", "-c"], input=raw)
    with tarfile.open(mode="r:", fileobj=io.BytesIO(raw)) as tf:
        for x in tf:
            if not x.isfile():
                continue
            n = Path(x.name).name
            target = None
            if n in (
                "ld-linux-aarch64.so.1",
                "libm.so.6",
                "libc.so.6",
                "libgcc_s.so.1",
                "libdl.so.2",
                "libpthread.so.0",
                "librt.so.1",
                "libresolv.so.2",
                "libnss_dns.so.2",
                "libnss_files.so.2",
            ):
                target = tmp / "lib" / n
            elif n == "apksigner-35.0.2.jar":
                target = tmp / "apksigner.jar"
            elif n == "apksig-0.9.jar":
                target = tmp / "apksig.jar"
            elif re.fullmatch(
                r"lib([A-Za-z0-9_-]+|fontconfig|freetype|expat|png16|brotli[a-z]+|bz2|z|uuid)\.so\.[0-9.]+",
                n,
            ):
                with tf.extractfile(x) as inp:
                    blob = inp.read()
                with tempfile.NamedTemporaryFile() as t:
                    t.write(blob)
                    t.flush()
                    meta = sp.check_output(["readelf", "-d", t.name], text=True)
                soname = re.search(r"SONAME.*?\[([A-Za-z0-9_.+-]+)\]", meta)
                check(soname, "no soname: " + n)
                (tmp / "lib" / soname[1]).write_bytes(blob)
            if target:
                with tf.extractfile(x) as inp, target.open("xb") as out:
                    shutil.copyfileobj(inp, out)
                target.chmod(0o700 if n == LOADER.name else 0o600)


def setup(offline=False):
    host()
    check(shutil.which("ar"), "需要 binutils")
    with locked(CACHE):
        if not ROOT.exists():
            with tempfile.TemporaryDirectory(dir=CACHE) as d:
                tmp = Path(d) / "tool"
                (tmp / "lib").mkdir(parents=True)
                for n, spec in LOCK.items():
                    f = fetch(n, spec, offline)
                    if n.endswith(".deb"):
                        deb(f, tmp)
                    if n.endswith(".apk"):
                        shutil.copyfile(f, tmp / "release.apk")
                    if n.endswith(".zip"):
                        with zipfile.ZipFile(f) as z, z.open(n[:-4]) as src, (tmp / "godot").open(
                            "wb"
                        ) as out:
                            shutil.copyfileobj(src, out)
                        (tmp / "godot").chmod(0o700)
                for sub in (
                    "platform-tools",
                    "build-tools/36.1.0",
                    "platforms/android-36",
                    "cmdline-tools/latest",
                ):
                    (tmp / "sdk" / sub).mkdir(parents=True)
                (tmp / "sdk/platform-tools/adb").symlink_to("/usr/bin/adb")
                w = tmp / "sdk/build-tools/36.1.0/apksigner"
                w.write_text("#!/bin/sh\nexec " + shlex.join(SIGN) + ' "$@"\n')
                w.chmod(0o700)
                for p in (LOADER, EDITOR, TEMPLATE, JAR, ROOT / "apksig.jar"):
                    check((tmp / p.relative_to(ROOT)).is_file(), "工具提取失败：" + p.name)
                needed = sp.check_output(["readelf", "-d", str(tmp / "godot")], text=True)
                sonames = re.findall(r"Shared library: \[([^]]+)\]", needed)
                missing = [x for x in sonames if not (tmp / "lib" / x).is_file()]
                check(not missing, "未准备动态库：" + ", ".join(missing))
                files = {
                    str(p.relative_to(tmp)): digest(p)
                    for p in tmp.rglob("*")
                    if p.is_file() and not p.is_symlink()
                }
                inventory(tmp, files)
                write_json(tmp / "inventory.json", files)
                tmp.rename(ROOT)
        return doctor()


# Hash of 42 deterministic outputs; the wrapper embeds CACHE.
PIN = "52a89e354131e5bb88301f343fed80815172d2addf272739dd8d00083dfd5776"
WRAPPER = "sdk/build-tools/36.1.0/apksigner"


def inventory(root, files):
    check(isinstance(files, dict) and not root.is_symlink(), "invalid tool inventory")
    data = dict(files)
    wrapper = "#!/bin/sh\nexec " + shlex.join(SIGN) + ' "$@"\n'
    check(
        data.pop(WRAPPER, None) == hashlib.sha256(wrapper.encode()).hexdigest(),
        "missing or changed SDK wrapper",
    )
    check(
        hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest() == PIN,
        "incomplete or unexpected tool inventory",
    )
    allowed = set(files) | {"inventory.json", "sdk/platform-tools/adb"}
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            check(name == "sdk/platform-tools/adb", "unexpected link: " + name)
        elif not path.is_dir():
            check(path.is_file() and name in allowed, "unexpected tool entry: " + name)
    for sub in ("sdk/platforms/android-36", "sdk/cmdline-tools/latest"):
        check((root / sub).is_dir(), "missing " + sub)
    for name in ("godot", "lib/ld-linux-aarch64.so.1", WRAPPER):
        check(os.access(root / name, os.X_OK), "not executable: " + name)


def doctor():
    host()
    check((ROOT / "inventory.json").is_file(), "先运行 setup")
    files = json.loads((ROOT / "inventory.json").read_text())
    inventory(ROOT, files)
    for k, h in files.items():
        check(
            not (ROOT / k).is_symlink() and digest(ROOT / k) == h,
            "工具已变化：" + k + "；改用新的 GODOT_PORT_CACHE 重建",
        )
    check(
        (SDK / "platform-tools/adb").resolve(strict=True) == Path("/usr/bin/adb").resolve(),
        "ADB 链接异常",
    )
    with tempfile.TemporaryDirectory() as d:
        version = sp.check_output(
            godot(d, "--version"), env=env(Path(d)), timeout=45, text=True
        ).strip()
        check(version == "4.8.stable.official.6b1d9928d", "版本不符：" + version)
        signer = sp.check_output(
            SIGN + ["version"], env=env(Path(d)), timeout=45, text=True
        ).strip()
        check(signer == "0.9", "unexpected apksigner version")
        check(
            digest(TEMPLATE) == next(v["sha256"] for k, v in LOCK.items() if k.endswith(".apk")),
            "template hash",
        )
        sdk_check = sp.check_output(
            [str(JAVA / "bin/java"), "-version"],
            env=env(Path(d)),
            timeout=30,
            text=True,
            stderr=sp.STDOUT,
        )
        check("17." in sdk_check, "需要 Java 17")
    return dict(
        runtime=REV,
        editor=version,
        apksigner=signer,
        template="official SHA256",
        cache=str(ROOT),
        files=len(files),
    )


def configure(home):
    conf = home / "config/godot/editor_settings-4.8.tres"
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text(
        '[gd_resource type="EditorSettings" format=3]\n\n[resource]\nexport/android/java_sdk_path = '
        + json.dumps(str(JAVA))
        + "\nexport/android/android_sdk_path = "
        + json.dumps(str(SDK))
        + "\n"
    )


def snapshot(src):
    result = {}
    for f in sorted(src.rglob("*")):
        rel = f.relative_to(src)
        if {".git", ".godot"}.intersection(rel.parts):
            continue
        check(
            not f.is_symlink() and (f.is_file() or f.is_dir()),
            "linked or special input: " + str(rel),
        )
        if f.is_file():
            result[str(rel)] = digest(f)
    return result


def unchanged(w, report, originals):
    for name, key in [("inputs.json", "input_manifest"), ("project/export_presets.cfg", "preset")]:
        p = w / name
        check(not p.is_symlink() and digest(p) == report[key], "changed: " + name)
    for p, key in [(Path(report["source"]), "source"), (w / "project", "stage")]:
        check(p.is_dir() and not p.is_symlink(), key + " directory moved or linked")
        current = snapshot(p)
        if key == "source":
            check(current == originals, "source changed")
        else:
            check(all(current.get(n) == h for n, h in originals.items()), "staged input changed")
            check(current == report["stage_snapshot"], "stage changed after export")
