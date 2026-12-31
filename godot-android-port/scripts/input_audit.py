"""Conservative read-only Godot text scan. Never runs project code."""
import re
from pathlib import Path


def summarize(root):
    root = Path(root)
    config = (root / 'project.godot').read_text(encoding='utf-8-sig')
    groups = re.split(r'(?m)^[ \t]*\[([\w./-]+)\][ \t]*(?:;[^\n]*)?$', config)
    actions, events, refs, buttons, skipped = [], set(), set(), set(), 0
    for section, body in zip(groups[1::2], groups[2::2]):
        if section != 'input':
            continue
        parts = re.split(r'(?m)^[ \t]*([^;#=\s][^=\n]*?)[ \t]*=[ \t]*(?=\{)', body)
        for name, value in zip(parts[1::2], parts[2::2]):
            kinds = set(re.findall(r'\bInputEvent\w+', value))
            events.update(kinds)
            actions.append(dict(name=name.strip('"'), events=sorted(kinds)))
    for f in sorted(root.rglob('*')):
        if {'.git', '.godot'} & set(f.relative_to(root).parts):
            continue
        if f.is_symlink() or f.suffix.lower() not in {'.gd', '.tscn', '.tres'} or not f.is_file():
            continue
        try:
            if f.stat().st_size > 2_000_000:
                skipped += 1
                continue
            s = f.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError):
            skipped += 1
            continue
        s = re.sub(r'(?m)^[ \t]*[#;].*$', '', s)
        events.update(re.findall(r'\b(?:TouchScreenButton|InputEvent\w+)\b', s))
        refs.update(re.findall(r'(?:is_action_\w+|get_action_strength|action_press|action_release)\s*\(\s*&?["\x27]([^"\x27\n]+)', s))
        for node in re.split(r'(?m)^\[node ', s)[1:]:
            if 'type="TouchScreenButton"' in node.partition('\n')[0]:
                buttons.update(re.findall(r'(?m)^action\s*=\s*&?"([^"\n]+)"', node))
    touch = events & {'TouchScreenButton','InputEventScreenTouch','InputEventScreenDrag'}
    status = ('touch_mapping_declared' if touch else
              'keyboard_only_no_explicit_touch_mapping' if events == {'InputEventKey'} else
              'no_explicit_touch_mapping_detected')
    return dict(actions=actions, event_types=sorted(events), action_refs=sorted(refs),
                touch_buttons=sorted(buttons), skipped=skipped, touch_mapping=status,
                touch_mapping_verified=False)
