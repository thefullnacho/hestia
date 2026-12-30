"""Launch an isolated MCP trial or its separate reviewer. No inherited store paths."""

import argparse
import os
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["new", "read", "propose", "save", "review"])
    parser.add_argument("root", nargs="?", type=Path)
    args = parser.parse_args()
    if args.mode == "new":
        root = Path(tempfile.mkdtemp(prefix="hestia-trial-")).resolve()
        (root / ".trial").touch(mode=0o600)
        print(root)
        return
    if (
        not args.root
        or not args.root.is_absolute()
        or not (args.root / ".trial").is_file()
    ):
        parser.error("Pass the absolute directory printed by new.")
    root = str(args.root.resolve())
    env = {
        "HOME": root,
        "HESTIA_ROOT": root,
        "HESTIA_MODULES": "records,inventory",
        "HESTIA_PERSON": "trial",
        "PYTHONUTF8": "1",
    }
    if args.mode == "review":
        script = "review_household.py"
    else:
        script = "mcp_server.py"
        env["HESTIA_MCP_HANDOFF"] = args.mode
    os.execve(
        sys.executable,
        [sys.executable, str(Path(__file__).resolve().with_name(script))],
        env,
    )


if __name__ == "__main__":
    main()
