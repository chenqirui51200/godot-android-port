from datetime import datetime, timezone
import json


def save(w, state, signed=None):
    phase = "package_verified" if signed else state["phase"]
    record = dict(
        time=datetime.now(timezone.utc).isoformat(),
        stage=phase,
        completed=state["passed"],
        exits=state.get("exit_codes", {}),
        assertions=state["assertions"],
        review=state.get("review_lines", {}),
    )
    for name in ["WORKLOG.md", "HANDOFF.md"]:
        p = w / name
        if p.is_symlink():
            raise ValueError("linked record")
        with p.open("a", encoding="utf-8") as f:
            if not f.tell():
                f.write(
                    "# " + name[:-3] + " · " + state["package"] + " " + state["version"] + "\n\n"
                )
                f.write(
                    "See inputs.json, build-state.json and phase logs. Only verification.json plus matching candidate SHA-256 establishes package verification.\n"
                )
            if name == "WORKLOG.md":
                f.write("\n    " + json.dumps(record) + "\n")
            elif signed:
                f.write(
                    "\n## Package verification\nSHA256: "
                    + signed["sha256"]
                    + "\n\nDisposable key: "
                    + str(signed["test_key"])
                    + "; raw paths checked: "
                    + str(len(state["assets"]))
                    + "; start assertions: "
                    + state["assertions"]
                    + ".\n"
                )
                f.write(
                    "\nStill untested: install, scene rendering, gameplay, touch, sound, resume, performance, upgrades. Review warnings, permissions, signer and orientation before device testing.\n"
                )
            else:
                f.write("\n- Last checkpoint: " + phase + " (not evidence of completion).\n")
