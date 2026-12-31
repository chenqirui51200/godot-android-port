"""Static checks only. No Godot imports, builds or source writes."""

from pathlib import Path
import json, re, unicodedata
from reads import references
from input_audit import summarize

PRIVATE = re.compile(
    r"(?i)(?:\.(?:jks|keystore|p12|pem|key|pfx|pkcs12|pkcs8|bks|apk|aab|zip|7z|rar|tar|tgz)(?:$|[./~])|(?:^|/)(?:\.env[^/]*|export_credentials\.cfg|keystore\.properties|key\.properties|local\.properties|id_rsa|id_ed25519|credentials[^/]*|secrets?[^/]*)(?:/|$))"
)
ENGINE = re.compile(r"\.(?:cs|csproj|gdextension|so|aar|dll|jar|gdnlib)$", re.I)


def parse(text):
    group, data, duplicates = "", {}, []
    for line in text.splitlines():
        # Keep quoted semicolons, drop trailing configuration comments.
        line = re.sub(
            r'"(?:\\.|[^"\\])*"|;.*', lambda m: "" if m[0][0] == ";" else m[0], line
        ).strip()
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1].strip()
        elif "=" in line and group in ("application", "autoload", "editor_plugins", ""):
            key, value = (s.strip() for s in line.split("=", 1))
            k = group + "/" + key
            if k in data:
                duplicates.append(k)
            data[k] = value
    return data, duplicates


def safe_raw(name):
    return (
        isinstance(name, str)
        and bool(re.fullmatch(r"[\w./-]+", name))
        and all(
            part and not part.startswith(".") and part not in ("addons", "android")
            for part in name.split("/")
        )
        and Path(name).name.lower()
        not in ("override.cfg", "export_presets.cfg", "plugin.cfg", "project.binary")
        and not PRIVATE.search(name)
        and not ENGINE.search(name)
        and not re.search(
            r"(?i)(?:\.(?:gd|tscn|tres|scn|res|godot|import|uid|pck)|/project\.godot)$", name
        )
    )


def scan(root):
    root = Path(root).resolve(strict=True)
    stop, review, warnings = [], [], []
    blocked = root / "project.godot"
    if blocked.is_symlink() or not blocked.is_file():
        raise ValueError("missing or linked project.godot")
    cfg, duplicates = parse(blocked.read_text(encoding="utf-8-sig"))
    if cfg.get("/config_version", "5") != "5":
        review.append("unexpected config_version")
    for k, v in cfg.items():
        if k.startswith("application/config/project_settings_override"):
            if k == "application/config/project_settings_override" and re.fullmatch(
                r'"user://[A-Za-z0-9_-]+[.](?:ini|cfg)"', v
            ):
                warnings.append(
                    "app-local settings override: test clean start and relaunch with saved settings"
                )
            else:
                review.append("settings override")
    if duplicates:
        review.append("duplicate settings: " + str(duplicates[:10]))
    features = cfg.get("application/config/features", "")
    try:
        parsed = json.loads(
            "[" + features.removeprefix("PackedStringArray(").removesuffix(")") + "]"
        )
        if not all(isinstance(item, str) for item in parsed):
            raise ValueError()
    except ValueError:
        review.append("invalid feature array")
        parsed = []
    for k in cfg:
        if k.startswith(("application/run/main_scene.", "application/config/features.")):
            review.append("platform override: " + k)
    vals = parsed
    if any(not v.isprintable() for v in vals):
        review.append("invalid feature text")
    if not re.fullmatch(r"PackedStringArray\(.*\)", features) or [
        v for v in vals if re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", v)
    ] != ["4.8"]:
        review.append("expected unambiguous Godot 4.8 features")
    if len(set(vals)) != len(vals):
        review.append("duplicate features")
    if any(f.lower() in ("c#", "mono", ".net") for f in vals):
        review.append("managed code feature")
    if any(k.startswith("editor_plugins/enabled.") for k in cfg) or cfg.get(
        "editor_plugins/enabled", ""
    ) not in ("", "PackedStringArray()", "[]"):
        review.append("editor plugins")
    dependencies = []
    resource_calls = []
    folded = {}
    files, uids, raw, dynamic = set(), {}, set(), []
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root)
        n = rel.as_posix()
        if f.is_symlink():
            stop.append("symlink: " + n)
            continue
        if {".godot", ".git"} & set(rel.parts):
            continue
        canon = unicodedata.normalize("NFC", n).casefold()
        if canon in folded:
            review.append("case or normalization collision: " + n + " vs " + folded[canon])
        folded[canon] = n
        if not n.isprintable() or "\\" in n or ":" in n:
            stop.append("unsafe filename: " + repr(n))
        if PRIVATE.search(n):
            stop.append("private file or build artifact: " + n)
            continue
        if (
            f.name in ("addons", "android", "export_presets.cfg", "override.cfg", "project.binary")
            or f.suffix.lower() in (".scn", ".res", ".pck")
            or ENGINE.search(n)
        ):
            review.append("manual review: " + n)
        if not f.is_file():
            if not f.is_dir():
                stop.append("special entry: " + n)
            continue
        if n.endswith("/project.godot"):
            review.append("nested project: " + n)
        if f.stat().st_size <= 2048:
            with f.open("rb") as probe:
                if probe.read(64).startswith(b"version https://git-lfs.github.com/spec/v1"):
                    review.append("unresolved Git LFS pointer: " + n)
        files.add(n)
        if f.suffix.lower() not in (".gd", ".tscn", ".tres", ".uid", ".import"):
            continue
        if f.stat().st_size > 2_000_000:
            review.append("large text resource: " + n)
            continue
        try:
            text = f.read_text(encoding="utf-8-sig")
        except UnicodeError:
            review.append("non UTF-8 resource: " + n)
            continue
        if n.endswith(".import"):
            target = n[:-7]
            src = re.findall(r'(?m)^\s*source_file\s*=\s*"([^"\n]+)"', text)
            if src != ["res://" + target] or not (root / target).is_file():
                review.append("missing or mismatched import source: " + n)
            for value in re.findall(
                r"(?m)^\s*(?:import_script/path|nodes/root_script)\s*=(.*)$", text
            ):
                if value.strip() not in ('""', "null"):
                    review.append("custom import script: " + n)
            m = re.search(r'(?m)^uid="(uid://\w+)"', text)
            uid = m[1] if m else ""
        elif n.endswith(".uid"):
            uid = text.strip()
            target = n[:-4]
        else:
            m = re.match(r'^\[gd_(?:scene|resource)\b[^\n]*?\buid="(uid://\w+)"', text)
            uid = m[1] if m else ""
            target = n
        if uid.startswith("uid://"):
            if uid in uids and uids[uid] != target:
                review.append("duplicate UID: " + uid)
            uids[uid] = target
        if re.search(r"(?m)^\s*@tool\b", text) or re.search(r"\bscript/source\s*=", text):
            review.append("tool or embedded script: " + n)
        if n.endswith((".tscn", ".tres")):
            for ref in re.findall(r'(?m)^\s*\[ext_resource\b[^\n]*?\bpath="([^"\n]+)"', text):
                dependencies.append((n, ref))
        if not n.endswith(".gd"):
            continue
        for num, call, kind, path in references(text):
            caller = f"{n}:{num}"
            if kind == "resource":
                if path:
                    dependencies.append((n, path))
                elif call == "preload":
                    review.append("unresolved preload: " + caller)
                else:
                    resource_calls.append(caller + " " + call)
            elif path and path.startswith("res://") and safe_raw(path[6:]):
                raw.add(path[6:])
            elif path and path.startswith("res://") and not call.startswith("DirAccess."):
                review.append("unsupported raw path: " + caller)
            else:
                dynamic.append(caller)
    main = "application/run/main_scene"
    refs = {main: cfg.get(main, "")}
    refs.update({k: v for k, v in cfg.items() if k.startswith("autoload/")})
    resolved = {}
    for key, v in refs.items():
        try:
            val = json.loads(v)
        except ValueError:
            val = None
        if not isinstance(val, str):
            review.append("missing or invalid " + key)
            continue
        val = val.removeprefix("*")
        name = val[6:] if val.startswith("res://") else uids.get(val)
        if not name or name not in files:
            review.append("missing or unresolved " + key + ": " + val)
        elif key == main and not name.endswith((".tscn", ".scn")):
            review.append("unexpected main scene type: " + name)
        elif key != main and not name.endswith((".gd", ".tscn", ".scn")):
            review.append("unexpected autoload type: " + name)
        else:
            resolved[key] = name
    if resource_calls:
        warnings.append("review indirect resource calls and test the actual levels")
    for k, v in cfg.items():
        if k.startswith("application/config/icon") and v not in ("", '""'):
            try:
                icon = json.loads(v)
            except ValueError:
                icon = None
            if not isinstance(icon, str):
                review.append("invalid icon: " + k)
            else:
                dependencies.append(("project.godot", icon))
    for caller, ref in dependencies:
        name = (
            ref[6:]
            if ref.startswith("res://")
            else uids.get(ref)
            if ref.startswith("uid://")
            else (Path(caller).parent / ref).as_posix()
        )
        if name in files and any(x.startswith(".") for x in Path(name).parts):
            review.append("hidden dependency: " + name)
        if name in files and any((q / ".gdignore").as_posix() in files for q in Path(name).parents):
            review.append("ignored dependency: " + name)
        if name not in files:
            review.append("unresolved dependency: " + caller + " -> " + ref)
    for name in sorted(set(resolved.values()) | raw):
        if any(x.startswith(".") for x in Path(name).parts):
            review.append("hidden resource: " + name)
        if any((q / ".gdignore").as_posix() in files for q in Path(name).parents):
            review.append("ignored resource: " + name)
    for name in raw:
        if name not in files:
            review.append("missing raw file: " + name)
    if raw:
        warnings.append("declare exact raw file paths with --raw before build")
    if dynamic:
        warnings.append("dynamic paths require review; declare files and --review-dynamic")
    info = summarize(root)
    info["actions_without_button_evidence"] = sorted(
        ({a["name"] for a in info["actions"]} | set(info["action_refs"]))
        - set(info["touch_buttons"])
    )
    if info["touch_buttons"]:
        warnings.append(
            "buttons may be in unused scenes; verify active scene and every core action"
        )
    status = "STOP" if stop else "REVIEW" if review or raw or dynamic else "STATIC_ONLY"
    settings = (blocked.read_text(encoding="utf-8-sig")).splitlines()
    config_hints = [
        line[:200]
        for line in settings
        if line.startswith(("renderer/", "window/", "common/physics", "run/max_fps"))
    ]
    return dict(
        resource_calls=resource_calls,
        config_hints=config_hints,
        status=status,
        stop=stop,
        review=review,
        notes=warnings,
        features=vals,
        resolved=resolved,
        required_raw=sorted(raw),
        dynamic=dynamic,
        input=info,
    )


def plan(source, audit, names, reviewed):
    from runtime import check, digest

    check(
        not audit["stop"] and not audit["review"],
        "review required: " + repr((audit["stop"] + audit["review"])[:10]),
    )
    missing = set(audit["required_raw"]) - set(names)
    check(not missing, "declare reviewed --raw paths: " + repr(sorted(missing)))
    check(
        not audit["dynamic"] or (reviewed and names),
        "inspect dynamic references first: " + repr(audit["dynamic"][:10]),
    )
    result = {}
    for name in sorted(set(names)):
        check(safe_raw(name), "unsafe raw asset name: " + str(name))
        check(
            not any((source / q / ".gdignore").exists() for q in Path(name).parents),
            "ignored raw asset: " + name,
        )
        p = source / name
        check(
            p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(source),
            "missing raw asset: " + name,
        )
        result[name] = digest(p)
    return result


def verify_assets(apk, expected):
    import hashlib, zipfile
    from runtime import check

    with zipfile.ZipFile(apk) as z:
        check(len(z.namelist()) == len(set(z.namelist())), "duplicate APK entries")
        for name, sha in expected.items():
            key = "assets/" + name
            check(key in z.namelist(), "missing APK asset: " + key)
            h = hashlib.sha256()
            with z.open(key) as f:
                for part in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(part)
            check(h.hexdigest() == sha, "raw asset changed: " + name)
