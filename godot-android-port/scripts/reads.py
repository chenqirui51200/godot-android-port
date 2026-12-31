"""Static GDScript hints, not a parser or an import sandbox."""

import re

TOK = re.compile(
    r'''(?s)""".*?"""|\x27{3}.*?\x27{3}|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\#[^\n]*'''
)


def masked(text):
    return TOK.sub(lambda m: " " * len(m[0]), text)


CALL = re.compile(r"""(?x)
  (?P<raw>\b(?:(?:ConfigFile|Image)\s*\.\s*new\s*\(\s*\)\s*\.\s*(?:load_encrypted_pass|load_encrypted|load)|FileAccess\s*\.\s*(?:open(?:_\w+)?|get_\w+|file_exists)|
  DirAccess\s*\.\s*(?:open|get_files_at|get_directories_at|dir_exists_absolute)|
  (?:Image|AudioStream\w+|ResourcePack)\s*\.\s*load_from_file|ProjectSettings\s*\.\s*load_resource_pack|ZIPReader\s*\.\s*open))
  |(?P<resource>\b(?:preload|change_scene_to_file)|(?<![\w.])load|\bResourceLoader\s*\.\s*(?:load_threaded_request|load|exists))
  |(?P<method>\b\w+\s*\.\s*(?:load_encrypted_pass|load_encrypted|load_from_file|load))
""")
ARG = re.compile(r"""\s*&?(["'])([^"'\\\n]+)\1\s*[,)]""")
CONST = re.compile(r"""\s*([A-Za-z_]\w*)\s*[,)]""")


def references(text):
    code = masked(text)
    constants = {}
    for m in re.finditer(r"(?m)^\s*const\s+(\w+)(?:\s*:\s*String)?\s*:?=", code):
        literal = re.match(r"""[ \t]*(["'])([^"'\\\n]+)\1[ \t]*(?:#.*)?(?:\n|$)""", text[m.end() :])
        if literal:
            constants[m[1]] = literal[2]
    readers = set(
        re.findall(
            r"\b(\w+)\s*(?::\s*\w+)?\s*:?=\s*(?:ConfigFile|Image|ZIPReader)\s*\.\s*new\s*\(", code
        )
    )
    for m in CALL.finditer(code):
        opening = re.match(r"\s*\(", code[m.end() :])
        if not opening:
            continue
        line = text.count("\n", 0, m.start()) + 1
        arg = text[m.end() + opening.end() :]
        literal = ARG.match(arg)
        key = CONST.match(arg)
        path = literal[2] if literal else constants.get(key[1]) if key else None
        name = re.sub(r"\s", "", m[0])
        kind = m.lastgroup
        if kind == "method":
            if name.partition(".")[0] not in readers and not (path and path.startswith("res://")):
                continue
            kind = "raw"
        if name != "preload" and (path or "").startswith("user://"):
            continue
        if name.startswith("DirAccess."):
            path = None
        yield line, name, kind, path
