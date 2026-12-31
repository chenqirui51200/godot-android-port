"""Conservative read-only Godot text scan. Never runs project code."""

import re
from pathlib import Path
from reads import masked as mask


def summarize(root):
    root = Path(root)
    config = (root / "project.godot").read_text(encoding="utf-8-sig")
    config = re.sub(
        r'"(?:\\.|[^"\\\n])*"|;[^\n]*', lambda m: "" if m[0].startswith(";") else m[0], config
    )
    groups = re.split(r"(?m)^[ \t]*\[([\w./-]+)\][ \t]*(?:;[^\n]*)?$", config)
    actions, events, refs, buttons, skipped = [], set(), set(), set(), 0
    for section, body in zip(groups[1::2], groups[2::2]):
        if section != "input":
            continue
        parts = re.split(r"(?m)^[ \t]*([^;#=\s][^=\n]*?)[ \t]*=[ \t]*(?=\{)", body)
        for name, value in zip(parts[1::2], parts[2::2]):
            kinds = set(re.findall(r"\bInputEvent\w+", value))
            events.update(kinds)
            actions.append(dict(name=name.strip('"'), events=sorted(kinds)))
    for f in sorted(root.rglob("*")):
        if {".git", ".godot"} & set(f.relative_to(root).parts):
            continue
        if f.is_symlink() or f.suffix.lower() not in {".gd", ".tscn", ".tres"} or not f.is_file():
            continue
        if any(x.startswith(".") for x in f.relative_to(root).parts) or any(
            (root / d / ".gdignore").exists() for d in f.relative_to(root).parents
        ):
            skipped += 1
            continue
        try:
            if f.stat().st_size > 2_000_000:
                skipped += 1
                continue
            s = f.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            skipped += 1
            continue
        s = re.sub(r"(?m)^[ \t]*[#;].*$", "", s)
        if f.suffix.lower() == ".gd":
            masked = mask(s)
            if re.search(r"\bInput\s*\.\s*is_(?:physical_)?key(?:_label)?_pressed\s*\(", masked):
                events.add("InputEventKey")
            if re.search(r"\bInput\s*\.\s*is_mouse_button_pressed\s*\(", masked):
                events.add("InputEventMouseButton")
            events.update(re.findall(r"\b(?:TouchScreenButton|InputEvent\w+)\b", masked))
            for call in re.finditer(
                r"\b(is_action(?:_\w+)?|get_action_(?:raw_)?strength|action_press|action_release|get_vector|get_axis)\s*\(",
                masked,
            ):
                args = s[call.end() : masked.find(")", call.end())]
                if call[1] in ("get_axis", "get_vector"):
                    refs.update(re.findall(r'["\x27]([^"\x27\n]+)["\x27]', args))
                else:
                    m = re.match(r'\s*&?["\x27]([^"\x27\n]+)', args)
                    if m:
                        refs.add(m[1])
            continue
        events.update(re.findall(r'\btype="(TouchScreenButton|InputEvent\w+)"', s))
        for node in re.split(r"(?m)^\[node ", s)[1:]:
            if 'type="TouchScreenButton"' in node.partition("\n")[0]:
                buttons.update(re.findall(r'(?m)^action\s*=\s*&?"([^"\n]+)"', node))
    touch = events & {"TouchScreenButton", "InputEventScreenTouch", "InputEventScreenDrag"}
    status = (
        "touch_mapping_declared"
        if touch
        else "keyboard_only_no_explicit_touch_mapping"
        if events == {"InputEventKey"}
        else "no_explicit_touch_mapping_detected"
    )
    return dict(
        actions=actions,
        event_types=sorted(events),
        action_refs=sorted(refs),
        touch_buttons=sorted(buttons),
        skipped=skipped,
        touch_mapping=status,
        touch_mapping_verified=False,
    )
