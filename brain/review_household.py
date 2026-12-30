"""Local terminal review for shared household changes. Never registered as an MCP tool."""

import json
import sqlite3

import household
import modules


def main():
    if not modules.module_on("records"):
        raise SystemExit("Records disabled.")
    while True:
        pending = household.read("pending")["items"]
        if not pending:
            print("No pending changes.")
            return
        item = pending[0]
        print(
            "Shared with all household clients if approved. Review these data fields:"
        )
        print(json.dumps(item, indent=2, ensure_ascii=True))
        if "closes" in item["batch"]:
            offset = 0
            while True:
                page = household.read("open", offset)
                step = next(
                    (r for r in page["items"] if r["id"] == item["batch"]["closes"]),
                    None,
                )
                if step or "next_offset" not in page:
                    break
                offset = page["next_offset"]
            print(
                "Completes:",
                json.dumps(
                    step["batch"]["next_step"] if step else "No matching open task"
                ),
            )
        answer = input("Type approve, reject, or Enter to leave pending: ").strip()
        if answer not in ("approve", "reject"):
            return
        household.decide(item, answer == "approve")
        print("Approved." if answer == "approve" else "Rejected.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, sqlite3.Error, OSError) as exc:
        raise SystemExit(f"Review stopped: {exc}") from None
