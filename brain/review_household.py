"""Local terminal review for shared household changes. Never registered as an MCP tool."""

import json
import sqlite3

import household
import modules


def main():
    if not modules.module_on("records"):
        raise SystemExit("Records disabled.")
    left = set()  # left pending this time, so the ones behind them can still be reached
    while True:
        offset, item = 0, None
        while item is None and offset is not None:
            page = household.read("pending", offset)
            item = next((r for r in page["items"] if r["id"] not in left), None)
            offset = page.get("next_offset")
        if item is None:
            print("No more pending changes." if left else "No pending changes.")
            return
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
        answer = input("Type approve, reject, stop, or Enter to leave pending: ").strip()
        if answer == "stop":
            return
        if answer not in ("approve", "reject"):
            left.add(item["id"])
            continue
        household.decide(item, answer == "approve")
        print("Approved." if answer == "approve" else "Rejected.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, sqlite3.Error, OSError) as exc:
        raise SystemExit(f"Review stopped: {exc}") from None
