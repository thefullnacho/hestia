"""The calendar's doors on the brain: the .ics feeds phones subscribe to, and the app's calendar
view. No model anywhere here.

Feeds are reads on the tailnet, like everything the brain serves (the network boundary is the
access control). The view's writes follow the goals and memory pages' guard: the page's own
header, the same origin and a JSON body, so a link or a form on another page cannot change the
calendar. Every write goes through calendar_store, so it lands in cal_history with who ("app")
and can be undone.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response

import calendar_ics
import calendar_store as store


def router() -> APIRouter:
    api = APIRouter()

    @api.get("/calendar/{name}.ics")
    async def ics_feed(name: str):
        """`house.ics` is everything; `<person>.ics` is that person's events and the whole house's."""
        if name == "house":
            person = None
        elif store.valid_key(name) and name in {r["person"] for r in await asyncio.to_thread(store.roster)}:
            person = name
        else:
            return JSONResponse({"error": "no such calendar"}, status_code=404)
        text = await asyncio.to_thread(calendar_ics.feed, person)
        return Response(text, media_type="text/calendar; charset=utf-8",
                        headers={"Cache-Control": "no-cache",
                                 "Content-Disposition": f'inline; filename="{name}.ics"'})

    return api
