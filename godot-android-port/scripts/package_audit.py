"""Inspection for the pinned non-Gradle template only."""

import struct, zipfile, hashlib, re
from runtime import check
from triage import PRIVATE


def inspect_manifest(apk, r, policy=None):
    with zipfile.ZipFile(apk) as z:
        manifest = z.read("AndroidManifest.xml")
    U16 = lambda at: struct.unpack_from("<H", manifest, at)[0]
    U32 = lambda at: struct.unpack_from("<I", manifest, at)[0]
    check(U16(0) == 3 and U32(4) == len(manifest), "manifest header")
    pool = []
    elements = []
    stack = []

    def var8(i):
        n = manifest[i]
        i += 1
        if n & 128:
            n = ((n & 127) << 8) | manifest[i]
            i += 1
        return n, i

    def var16(i):
        n = U16(i)
        i += 2
        if n & 32768:
            n = ((n & 32767) << 16) | U16(i)
            i += 2
        return n, i

    def text(i):
        return pool[i] if i < len(pool) else None

    pos = U16(2)
    while pos < len(manifest):
        kind, header, size = struct.unpack_from("<HHI", manifest, pos)
        check(size >= header >= 8 and pos + size <= len(manifest), "manifest chunk")
        if kind == 1:
            count = U32(pos + 8)
            utf8 = U32(pos + 16) & 256
            start = pos + U32(pos + 20)
            for idx in range(count):
                i = start + U32(pos + header + 4 * idx)
                if utf8:
                    _, i = var8(i)
                    n, i = var8(i)
                    pool.append(manifest[i : i + n].decode("utf8"))
                else:
                    n, i = var16(i)
                    pool.append(manifest[i : i + 2 * n].decode("utf-16-le"))
        if kind == 0x102:
            e = pos + 16
            name = text(U32(e + 4))
            off, asz, n = struct.unpack_from("<HHH", manifest, e + 8)
            attrs = {}
            for j in range(n):
                p = e + off + j * asz
                k = text(U32(p + 4))
                raw = text(U32(p + 8))
                typ = manifest[p + 15]
                val = U32(p + 16)
                check(k and k not in attrs, "duplicate attribute")
                attrs[k] = (
                    text(val)
                    if typ == 3
                    else bool(val)
                    if typ == 18
                    else val
                    if typ in (16, 17)
                    else raw
                )
            elements.append((name, attrs, tuple(stack), len(elements)))
            stack.append((name, len(elements) - 1))
        elif kind == 0x103:
            check(stack and stack[-1][0] == text(U32(pos + 20)), "unexpected end tag")
            stack.pop()
        pos += size
    check(
        not stack
        and all(
            sum(tag == key for tag, *_ in elements) == 1
            for key in ("manifest", "application", "uses-sdk")
        ),
        "manifest structure",
    )
    m = next(a for tag, a, _, _ in elements if tag == "manifest")
    s = next(a for tag, a, _, _ in elements if tag == "uses-sdk")
    app = next(a for tag, a, _, _ in elements if tag == "application")
    activities = {a["name"]: a for t, a, _, _ in elements if t == "activity"}
    launchers = []
    for kind, a, _, idx in elements:
        if (
            kind not in ("activity", "activity-alias")
            or not a.get("enabled", True)
            or not a.get("exported")
        ):
            continue
        for t, _, parents, filter_idx in elements:
            if t != "intent-filter" or not parents or parents[-1][1] != idx:
                continue
            details = {
                (k, b.get("name")) for k, b, anc, _ in elements if anc and anc[-1][1] == filter_idx
            }
            if {
                ("action", "android.intent.action.MAIN"),
                ("category", "android.intent.category.LAUNCHER"),
            } <= details:
                launchers.append((a["name"], activities[a.get("targetActivity", a["name"])]))
    perms = [
        a.get("name")
        for t, a, _, _ in elements
        if t in ("uses-permission", "uses-permission-sdk-23", "uses-permission-sdk-m")
    ]
    with zipfile.ZipFile(apk) as z:
        if app.get("extractNativeLibs") is False:
            with open(apk, "rb") as disk:
                for i in z.infolist():
                    if not (i.filename.startswith("lib/") and i.filename.endswith(".so")):
                        continue
                    disk.seek(i.header_offset + 26)
                    a, b = struct.unpack("<HH", disk.read(4))
                    offset = i.header_offset + 30 + a + b
                    check(
                        i.compress_type == 0 and offset % 4096 == 0,
                        f"{i.filename}: incompatible with extractNativeLibs=false",
                    )

    check(
        m.get("package") == r["package"]
        and int(r["code"]) == m.get("versionCode")
        and r["version"] == m.get("versionName"),
        "identity",
    )
    check(
        app.get("enabled", True)
        and len(launchers) == 1
        and launchers[0][1].get("enabled", True)
        and not app.get("debuggable", False)
        and s.get("minSdkVersion")
        and s.get("targetSdkVersion"),
        "launcher/sdk/debug",
    )
    if policy is not None:
        check(sorted(perms) == sorted(policy["permissions"]), "unexpected permissions")
        check(
            (s["minSdkVersion"], s["targetSdkVersion"])
            == (policy["min_sdk"], policy["target_sdk"]),
            "unexpected SDK",
        )
        check(
            all(a.get("screenOrientation") == policy["orientation"] for _, a in launchers),
            "unexpected orientation",
        )
    return dict(
        manifest=m,
        sdk=s,
        launchers=[[n, x] for n, x in launchers],
        permissions=perms,
        extract_native_libs=app.get("extractNativeLibs"),
        debuggable=app.get("debuggable", False),
    )


def inspect_apk(apk, r, policy=None):
    # Signing changes ZIP offsets and META-INF, not game bytes.
    with zipfile.ZipFile(apk) as z:
        names = set(z.namelist())
        check(len(names) == len(z.infolist()), "duplicate entry")
        check(
            {
                "AndroidManifest.xml",
                "classes.dex",
                "lib/arm64-v8a/libgodot_android.so",
                "assets/project.binary",
            }
            <= names,
            "APK layout",
        )
        check(
            {n.split("/")[1] for n in names if n.startswith("lib/") and n.endswith(".so")}
            == {"arm64-v8a"},
            "ABI",
        )
        payload = {}
        for i in z.infolist():
            n = i.filename
            check(
                not PRIVATE.search(n)
                and not n.startswith("/")
                and "\\" not in n
                and ".." not in n.split("/"),
                "unsafe APK entry: " + n,
            )
            if re.fullmatch(r"META-INF/(?:MANIFEST[.]MF|[^/]+[.](?:RSA|DSA|EC|SF))", n, re.I):
                continue
            h = hashlib.sha256()
            with z.open(i) as stream:
                for chunk in iter(lambda: stream.read(1 << 20), b""):
                    h.update(chunk)
            payload[n] = h.hexdigest()
        for n, h in r["assets"].items():
            check(payload.get("assets/" + n) == h, "raw mismatch: " + n)
    return dict(**inspect_manifest(apk, r, policy), payload=payload)
