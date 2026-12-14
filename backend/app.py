"""StallBreaker API. Run from the repo root:  .venv/bin/python -m uvicorn backend.app:app --port 8000"""
import asyncio
import functools
import logging
import os
import re
from typing import Literal

from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import agent, ask, clockwork, customer_page, customers, days, db, feed, guard, intake, llm, marks, new_order, notices, photos, precheck, repo, roles, seed, shops, stalls, stock, technicians, today, who

app = FastAPI(title="StallBreaker", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Day-Version"])

logger = logging.getLogger(__name__)

_shared = {}  # shop -> the one shared day's database, for a request that names no visitor's day
_lock = days.lock  # one lock for the shared day and every visitor's day
READ_ONLY_POSTS = {"/api/intake", "/api/late/check"}  # these answer a question and change nothing
REQUEST_BOUND_POSTS = {"/api/requests/answer", "/api/requests/receive", "/api/late/confirm"}
# "Started" and "done" (spec 139), a note and a photo (spec 140) stand on their own: they are kept whatever else changed meanwhile.
STAND_ALONE = ("/api/jobs/", "/api/notes", "/api/photos")
PHOTO_READ = "/read"  # reading a photo answers a question and changes nothing
SHORTAGE_PATH = "/api/shortages"
CUSTOMER_LINK = re.compile(r"^/api/c/([A-Za-z0-9_-]{8,64})(?:/|$)")  # a customer's own page (spec 156)
CLOCK_POSTS = {"/api/clock/tick"}  # time passing, and what happens by itself as it does (spec 154)
SAVE_ATTEMPTS = 3
DAY_CONFLICT = "The day changed while you were doing that. Look again, then repeat it if it still applies."
DAY_UNAVAILABLE = "The day could not be saved or loaded just now. Nothing was changed. Try again."


def one_at_a_time(handler):
    """Requests share one database connection and the solver, so they run one after another."""
    @functools.wraps(handler)
    def wrapped(*args, **kwargs):
        with _lock:
            return handler(*args, **kwargs)
    return wrapped


def conn():
    """The database for this request: the visitor's own day (spec 117), or the one shared day, of the shop it names (spec 144)."""
    day = days.current.get()
    if day is not None:
        return days.connection(day)
    shop = shops.current.get()
    if shop not in _shared:
        path = db.DB_PATH if shop == shops.MAIN else f"{db.DB_PATH}.{shop}"
        fresh = not os.path.exists(path)
        _shared[shop] = db.connect(path)
        if fresh or _shared[shop].execute("SELECT COUNT(*) FROM repair_orders").fetchone()[0] == 0:
            seed.build(_shared[shop], shop=shop)
    return _shared[shop]


@app.middleware("http")
async def demo_day(request: Request, call_next):
    """Pick the visitor's day from the X-Demo-Day header, bring it up to date, and save it after a change."""
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    slot = None
    link = CUSTOMER_LINK.match(request.url.path)
    if link:  # a customer's private link names its own day and shop on the server, never in the address (spec 156 rule 2)
        found = await run_in_threadpool(days.find_link, link.group(1))
        if found is None:
            return JSONResponse({"detail": "This link does not open a car. Ask the service desk for a new one."}, status_code=404)
        slot, shop = found
    else:
        shop = request.headers.get("x-shop") or shops.MAIN
    if shops.get(shop) is None:
        return JSONResponse({"detail": "There is no such shop."}, status_code=400)
    in_shop = shops.current.set(shop)
    try:
        if link and slot is None:
            return await call_next(request)  # the shared day
        return await _in_shop(request, call_next, shop, slot)
    finally:
        shops.current.reset(in_shop)


async def _in_shop(request, call_next, shop, slot=None):
    day = slot
    if day is None:
        day = request.headers.get("x-demo-day")
        if day is None:
            return await call_next(request)
        if not days.ID.fullmatch(day):
            return JSONResponse({"detail": "That demo day id is not valid."}, status_code=400)
        day = days.slot(day, shop)  # each shop's part of the visitor's day is kept on its own (spec 144 rule 9)
    try:
        known = max(0, int(request.headers.get("x-day-version", "0")))
    except ValueError:
        known = 0
    token = days.current.set(day)
    lock = days.request_locks[hash(day) % len(days.request_locks)]
    try:
        while not lock.acquire(blocking=False):
            await asyncio.sleep(0.01)
        try:
            return await _serve_day(request, call_next, day, known)
        finally:
            lock.release()
    finally:
        days.current.reset(token)


def _time_passes(day):
    """Time runs on in every server copy from the clock the day was saved with, so time alone is never saved (spec 154 rule 4)."""
    with days.lock:
        day_conn = days.connection(day)
        if clockwork.pass_time(day_conn):
            day_conn.commit()


async def _serve_day(request, call_next, day, known):
    if os.environ.get("VERCEL") == "1" and days.store is None:
        return JSONResponse({"detail": "Hosted demo storage is unavailable."}, status_code=503)
    path = request.url.path
    if request.method == "POST" and (path == SHORTAGE_PATH or (path.startswith("/api/jobs/") and path.endswith("/start"))):
        # These endpoints can replay their validated input after a competing snapshot write.
        request.state.known_day_version = known
        request.state.look = request.headers.get("x-day-shared") == "1" or request.headers.get("x-day-version") is None  # spec 123 rule 1
        return await call_next(request)
    version = None
    before = None
    # With no model set up, a plan's words are worked out from the plan each time and nothing is saved (spec 103 rule 9).
    just_words = path.endswith("/words") and llm.reader() is None
    read_only = path in READ_ONLY_POSTS or (path.startswith("/api/photos/") and path.endswith(PHOTO_READ))
    changed = request.method == "POST" and not read_only and not just_words
    try:
        # Storage is searched for newer versions only for a shared day, or a caller that keeps no version (spec 123 rule 1).
        look = request.headers.get("x-day-shared") == "1" or request.headers.get("x-day-version") is None
        version = await run_in_threadpool(days.catch_up, day, known, look)
        await run_in_threadpool(_time_passes, day)
        # A screen is out of date only for what a person did since it last looked, not for time passing (spec 154 rule 5).
        by_person = path not in CLOCK_POSTS
        last_person = await run_in_threadpool(days.person_version_of, day)
        stale = known < (last_person or 0)  # a day no person has changed yet has nothing to be out of date about
        if (changed and by_person and stale and request.headers.get("x-day-version") is not None
                and path not in REQUEST_BOUND_POSTS and not path.startswith(STAND_ALONE)):
            raise days.StoreConflict(day)
        if changed:
            before = await run_in_threadpool(days.snapshot, day)
        response = await call_next(request)
        if changed and response.status_code < 400:
            if not getattr(request.state, "unchanged", False):
                version = await run_in_threadpool(days.saved, day, version, by_person)
        elif before is not None:
            await run_in_threadpool(days.restore, day, before)
    except days.StoreConflict:
        if before is not None:
            await run_in_threadpool(days.restore, day, before)
        response = JSONResponse({"detail": DAY_CONFLICT}, status_code=409)
    except Exception:
        logger.exception("Demo day request failed")
        if before is not None:
            await run_in_threadpool(days.restore, day, before)
        response = JSONResponse({"detail": DAY_UNAVAILABLE}, status_code=503)
    if version is not None:
        response.headers["X-Day-Version"] = str(version)
    return response


class Clock(BaseModel):
    now_min: int = Field(ge=0, le=600, description="Minutes after 08:00")


class Autonomy(BaseModel):
    level: str = Field(pattern=r"^(off|plan|act)$", description="off: nothing on its own; plan: draws up plans; act: also carries out what trades nothing off")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=300, description="What the service manager typed or said")


class CustomerReply(BaseModel):
    answer: Literal["fine", "tomorrow", "call"]


class CustomerDecision(BaseModel):
    yes: bool


TOKEN = Path(pattern=r"^[A-Za-z0-9_-]{8,64}$")


class ClockRun(BaseModel):
    running: bool
    speed: int | None = Field(default=None, description="Shop minutes for each real minute: 1, 10 or 30")


class ShortageReport(BaseModel):
    ro_id: str = Field(pattern=r"^RO-\d{1,6}$")
    part_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Z0-9-]+$")


class ShortageReview(ShortageReport):
    answer: Literal["confirmed", "cannot_supply", "different_quote"]
    cost: float | None = Field(default=None, ge=0, le=100000)
    lead_minutes: int | None = Field(default=None, ge=0, le=900)


class StallReport(ShortageReport):
    force_source: str | None = Field(default=None, max_length=20, pattern=r"^[a-z]+$")
    force_bay: str | None = Field(default=None, pattern=r"^(hold|roll_out)$", description="Keep the car in its bay, or roll it out, whatever the engine advises")


class SupplierEvent(ShortageReport):
    request_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    request_revision: int = Field(ge=1)


class LatePart(SupplierEvent):
    arrives_min: int = Field(ge=0, le=900, description="New arrival time, minutes after 08:00")


class Replan(SupplierEvent):
    arrives_min: int | None = Field(default=None, ge=0, le=900, description="The new arrival time the source gave, if it gave one")
    cannot_supply: bool = Field(default=False, description="The source said it cannot supply the part")
    force_source: str | None = Field(default=None, max_length=20, pattern=r"^[a-z]+$")


class Answer(SupplierEvent):
    answer: str = Field(pattern=r"^(confirmed|received)$")


class Note(BaseModel):
    text: str = Field(min_length=1, max_length=600, description="What the technician typed or said")
    speaker: str | None = Field(default=None, min_length=1, max_length=40, description="The technician whose screen the note came from, if any")


class Received(BaseModel):
    ro_id: str = Field(pattern=r"^RO-\d{1,6}$")
    part_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Z0-9-]+$")
    request_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    request_revision: int = Field(ge=1)


class Delivery(BaseModel):
    items: list[Received] = Field(min_length=1, max_length=20)


class ShelfCount(BaseModel):
    part_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Z0-9-]+$")
    on_hand: int = Field(ge=0, le=999)


class OrderAhead(BaseModel):
    above_limit: bool = False


class NewOrder(BaseModel):
    customer: str = Field(min_length=1, max_length=80)
    vehicle: str = Field(min_length=1, max_length=80)
    job_code: str = Field(pattern=r"^[A-Z]{2,8}$")
    promise_min: int = Field(ge=0, le=600, description="Minutes after 08:00")


class PlainNote(BaseModel):
    text: str = Field(min_length=1, max_length=600, description="The technician's own words for the service manager")


class NewPhoto(BaseModel):
    ro_id: str = Field(pattern=r"^RO-\d{1,6}$")
    image: str = Field(min_length=1, max_length=600_000, description="A JPEG of at most 300 KB, as base64")


class WordsFor(BaseModel):
    option: str = Field(pattern=r"^[a-z_]{1,30}$")


class Approval(BaseModel):
    plan_version: int = Field(ge=1)
    ro_id: str | None = Field(default=None, pattern=r"^RO-\d{1,6}$")
    option: str = Field(pattern=r"^[a-z_]{1,30}$")


def _guard(work):
    """Turn the stall flow's own errors into HTTP errors with a readable message."""
    try:
        return work()
    except stalls.StallError as e:
        raise HTTPException(status_code=e.status, detail=e.message)


@app.get("/api/health")
@one_at_a_time
def health():
    import ortools
    return {"ok": True, "solver": f"OR-Tools {ortools.__version__}"}


@app.get("/api/shops")
def get_shops():
    """The shops to sign in to. Needs nobody to be signed in (spec 144 rule 8)."""
    return shops.listing()


@app.get("/api/people")
@one_at_a_time
def get_people():
    """The names on the sign-in page. Needs nobody to be signed in (spec 138 rule 2)."""
    return who.people(conn())


@app.get("/api/day")
@one_at_a_time
def get_day(c: who.Caller = who.ANYONE):
    """The day, as the person asking is sent it: a technician gets their own jobs only (spec 138 rule 6)."""
    who.name(conn(), c)
    return who.day_for(c, repo.day(conn()))


@app.post("/api/clock", dependencies=[who.MANAGER])
@one_at_a_time
def set_clock(body: Clock):
    """Move the demo clock. The plan does not change; only what counts as done, running or still to come."""
    if db.get_meta(conn(), "now_min", 0) != body.now_min:
        db.set_meta(conn(), "now_min", body.now_min, commit=False)
        clockwork.moved_by_hand(conn())  # a running clock carries on from the new time (spec 154 rule 3)
        db.bump_plan_version(conn())  # a plan drafted at another time of day must not be approved
        stalls.refresh_early(conn())  # a job offered an earlier slot is offered the one that fits this time (spec 146 rule 10)
        conn().commit()
    return repo.day(conn())


@app.post("/api/clock/run", dependencies=[who.MANAGER])
@one_at_a_time
def run_clock(body: ClockRun):
    """Let the shop's clock run by itself at a speed, or hold it where it is (spec 154 rule 3)."""
    if body.speed is not None and body.speed not in clockwork.SPEEDS:
        raise HTTPException(status_code=422, detail="The clock runs at real time, 10 times or 30 times as fast.")
    with conn() as day_conn:
        clockwork.tick(day_conn)  # what happened up to this moment happens first
        if body.running:
            clockwork.start(day_conn, body.speed)
        else:
            clockwork.stop(day_conn)
    return repo.day(conn())


@app.post("/api/agent", dependencies=[who.MANAGER])
@one_at_a_time
def set_autonomy(body: Autonomy):
    """How much StallBreaker does on its own (spec 155 rule 1). Only the service manager sets it."""
    with conn() as day_conn:
        agent.set_level(day_conn, body.level)
    return repo.day(conn())


@app.post("/api/agent/actions/{action_id}/undo")
@one_at_a_time
def undo_agent(action_id: int = Path(ge=1, le=2**53), c: who.Caller = who.MANAGER):
    """Put back what StallBreaker did, within a few shop minutes and while nothing else has changed (spec 155 rule 7)."""
    with conn() as day_conn:
        try:
            agent.undo(day_conn, action_id, who.name(day_conn, c))
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
    return repo.day(conn())


@app.post("/api/ask", dependencies=[who.MANAGER])
@one_at_a_time
def ask_stallbreaker(body: Question, request: Request):
    """Ask StallBreaker about the day in plain words (spec 157). It reads the day; one tool draws up plans to compare,
    and nothing it does approves or changes the schedule."""
    with conn() as day_conn:
        try:
            said = ask.answer(day_conn, " ".join(body.question.split()))
        except ask.Refused as e:
            raise HTTPException(status_code=422, detail=str(e))
    if not said["proposal_id"]:
        request.state.unchanged = True  # only drawing up plans changes the day
    return said


@app.post("/api/customers/{ro_id}/link", dependencies=[who.MANAGER])
@one_at_a_time
def customer_link(ro_id: str = Path(pattern=r"^RO-\d{1,6}$")):
    """The private link to one customer's page (spec 156 rule 1). Only the service manager gives it out."""
    with conn() as day_conn:
        try:
            token = customer_page.link(day_conn, ro_id)
        except LookupError:
            raise HTTPException(status_code=404, detail=f"There is no repair order {ro_id}.")
    days.save_link(token, days.current.get(), shops.current.get())
    return {"token": token}


@app.post("/api/notices/{notice_id}/ask-customer")
@one_at_a_time
def ask_customer(notice_id: int = Path(ge=1, le=2**53), c: who.Caller = who.MANAGER):
    """Pass a technician's extra work or question on to the customer's page (spec 156 rule 5)."""
    with conn() as day_conn:
        try:
            customer_page.ask(day_conn, notice_id, who.name(day_conn, c))
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
    return {"ok": True}


@app.get("/api/c/{token}")
@one_at_a_time
def customer_view(token: str = TOKEN):
    """A customer's own car, by their private link (spec 156 rules 2 and 3). No sign-in; nothing else is shown."""
    try:
        return customer_page.view(conn(), token)
    except customer_page.NotFound:
        raise HTTPException(status_code=404, detail="This link does not open a car. Ask the service desk for a new one.")


@app.post("/api/c/{token}/reply")
@one_at_a_time
def customer_reply(body: CustomerReply, token: str = TOKEN):
    """The customer answers a delay (spec 156 rule 4)."""
    with conn() as day_conn:
        try:
            customer_page.reply(day_conn, token, body.answer)
        except customer_page.NotFound:
            raise HTTPException(status_code=404, detail="This link does not open a car. Ask the service desk for a new one.")
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
    return customer_page.view(conn(), token)


@app.post("/api/c/{token}/asks/{ask_id}")
@one_at_a_time
def customer_decides(body: CustomerDecision, token: str = TOKEN, ask_id: int = Path(ge=1, le=2**53)):
    """The customer says yes or no to extra work (spec 156 rule 5)."""
    with conn() as day_conn:
        try:
            customer_page.decide(day_conn, token, ask_id, body.yes)
        except customer_page.NotFound:
            raise HTTPException(status_code=404, detail="This link does not open a car. Ask the service desk for a new one.")
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
    return customer_page.view(conn(), token)


@app.post("/api/clock/tick")
@one_at_a_time
def clock_tick(request: Request, c: who.Caller = who.ANYONE):
    """Bring the day up to the time the clock has reached, with what happened by itself meanwhile (spec 154 rule 4).
    Every screen asks this as it refreshes; when nothing is due, nothing is saved."""
    with conn() as day_conn:
        changed, to_save = clockwork.tick(day_conn)
    try:
        with conn() as day_conn:  # what StallBreaker does about it (spec 155); its own transaction, so a failure leaves the clock moving
            acted = agent.step(day_conn)
    except Exception:
        logger.exception("StallBreaker could not act on this tick")
        conn().rollback()
        acted = False
    changed = changed or acted
    if not (to_save or acted):  # time passing alone is not saved: every server copy works it out from the clock (spec 154 rule 4)
        request.state.unchanged = True
    return {"changed": changed, "now_min": db.get_meta(conn(), "now_min", 0), "clock": clockwork.state(conn())}


@app.post("/api/reset", dependencies=[who.MANAGER])
@one_at_a_time
def reset(seed_value: int | None = None):
    """Rebuild the demo day of the shop it was asked in from scratch (spec 144 rule 10)."""
    if seed_value is not None and not 0 <= seed_value <= 10**6:
        raise HTTPException(status_code=422, detail="seed_value must be between 0 and 1,000,000")
    info = seed.build(conn(), seed=seed_value, shop=shops.current.get())
    return {"reset": info, "day": repo.day(conn())}


@app.get("/api/log", dependencies=[who.MANAGER])
@one_at_a_time
def log():
    import json
    asked = notices.by_decision(conn())  # who each approved plan had to reach, and whether it did (spec 125)
    return [{"id": r["id"], "at_min": r["at_min"], "kind": r["kind"], "detail": json.loads(r["detail"]),
             **({"notices": asked.get(r["id"], [])} if r["kind"] in roles.DECISIONS else {})}
            for r in conn().execute("SELECT * FROM audit_log ORDER BY id DESC")]


@app.post("/api/stalls", dependencies=[who.MANAGER])
@one_at_a_time
def report_stall(body: StallReport):
    """A part is missing for a repair order. Returns the sources and the plan options."""
    return _guard(lambda: stalls.propose(conn(), body.ro_id, body.part_id, body.force_source, body.force_bay))


def _save_observation(request, apply):
    """Apply an observation again if a different worker saves a newer copy first."""
    day = days.current.get()
    if day is None:
        return apply()[1]

    version = epoch = None
    try:
        for _ in range(SAVE_ATTEMPTS):
            version = days.catch_up(day, request.state.known_day_version, request.state.look)
            _time_passes(day)  # what is recorded next carries the shop's time as it is now (spec 154 rule 4)
            current_epoch = db.get_meta(conn(), "epoch", 0)
            if epoch is not None and epoch != current_epoch:
                break  # the old observation does not belong to the reset day
            epoch = current_epoch
            before = days.snapshot(day)
            try:
                changed, result = apply()
                if changed:
                    version = days.saved(day, version)
            except days.StoreConflict:
                days.restore(day, before)
                continue
            except Exception:
                days.restore(day, before)
                raise
            return JSONResponse(result, headers={"X-Day-Version": str(version)})
        raise days.StoreConflict(day)
    except HTTPException:
        raise
    except days.StoreConflict:
        headers = {"X-Day-Version": str(version)} if version is not None else None
        raise HTTPException(409, DAY_CONFLICT, headers=headers)
    except Exception:
        logger.exception("Day observation could not be saved")
        raise HTTPException(503, DAY_UNAVAILABLE)


@app.post(SHORTAGE_PATH)
@one_at_a_time
def report_shortage(body: ShortageReport, request: Request, c: who.Caller = who.ANYONE):
    """Acknowledge an observed shortage once it is saved, without drafting a plan. Anyone on the floor may report one."""
    def apply():
        changed = _guard(lambda: stalls.record_shortage(conn(), body.ro_id, body.part_id, who.name(conn(), c), parts_first=c.role == "technician"))
        return changed, body.model_dump()

    return _save_observation(request, apply)


@app.post("/api/shortages/review")
@one_at_a_time
def review_shortage(body: ShortageReview, c: who.Caller = who.only("parts")):
    with conn() as day_conn:
        result = _guard(lambda: stalls.review_shortage(day_conn, body.ro_id, body.part_id, body.answer, who.name(day_conn, c),
                                                        cost=body.cost, lead_minutes=body.lead_minutes))
        return {**result, "day": who.day_for(c, repo.day(day_conn))}


@app.get("/api/proposals/{proposal_id}", dependencies=[who.DESK])
@one_at_a_time
def get_proposal(proposal_id: str):
    return _guard(lambda: stalls.get(conn(), proposal_id))


@app.post("/api/proposals/{proposal_id}/approve")
@one_at_a_time
def approve_proposal(proposal_id: str, body: Approval, c: who.Caller = who.MANAGER):
    with conn() as day_conn:
        decided = _guard(lambda: stalls.approve(day_conn, proposal_id, body.option, body.plan_version, body.ro_id, who.name(day_conn, c)))
        return {"decided": decided, "day": repo.day(day_conn)}


@app.post("/api/proposals/{proposal_id}/words", dependencies=[who.MANAGER])
@one_at_a_time
def proposal_words(proposal_id: str, body: WordsFor):
    """Why this plan, and a draft message for each customer it makes late (spec 103). Changes no plan."""
    return _guard(lambda: stalls.words_for(conn(), proposal_id, body.option))


@app.post("/api/proposals/{proposal_id}/dismiss", dependencies=[who.MANAGER])
@one_at_a_time
def dismiss_proposal(proposal_id: str):
    _guard(lambda: stalls.dismiss(conn(), proposal_id))
    return repo.day(conn())


@app.post("/api/intake")
@one_at_a_time
def read_note(body: Note, c: who.Caller = who.ANYONE):
    """Read a technician's note into a repair order and a part. Saves nothing: a person confirms the reading first.
    A note from a technician's screen is theirs, whatever the request says (spec 138 rule 8)."""
    who.name(conn(), c)
    try:
        return intake.read(conn(), body.text, c.person if c.role == "technician" else body.speaker)
    except intake.UnknownSpeaker:
        raise HTTPException(status_code=422, detail="That speaker is not a technician of this day.")


@app.get("/api/intake/info", dependencies=[who.ANYONE])
@one_at_a_time
def intake_info():
    """Which reader is in use, whether notes leave the machine, and how the reader scored on the test notes."""
    return intake.info()


@app.get("/api/precheck", dependencies=[who.DESK])
@one_at_a_time
def get_precheck():
    """Jobs that will be short of a part, and whether each can be fixed without touching the schedule."""
    return precheck.run(conn())


@app.get("/api/roles")
@one_at_a_time
def get_roles(c: who.Caller = who.ANYONE):
    """What waits on people and whose turn it is (spec 122), as the person asking is sent it (spec 138 rules 7, 9)."""
    who.name(conn(), c)
    return roles.now(conn(), c.role, c.person)


@app.get("/api/today", dependencies=[who.MANAGER])
@one_at_a_time
def get_today():
    """The service manager's first page: promises, work, bays and parts on the way (spec 132). Changes nothing."""
    return today.run(conn())


@app.get("/api/customers", dependencies=[who.MANAGER])
@one_at_a_time
def get_customers():
    """Every customer of the day, how their car stands against its promise, and who has been told (spec 135). Changes nothing."""
    return customers.run(conn())


@app.get("/api/technicians", dependencies=[who.MANAGER])
@one_at_a_time
def get_technicians():
    """Each technician's day, what they are on now and how much of it is free (spec 136). Changes nothing."""
    return technicians.run(conn())


@app.get("/api/stock", dependencies=[who.DESK])
@one_at_a_time
def get_stock():
    """The parts shelf: what is here, needed, short and on order, and what the sister stores hold (spec 133). Changes nothing."""
    return stock.run(conn())


@app.get("/api/feed")
@one_at_a_time
def get_feed(role: Literal["manager", "technician", "parts"] | None = None, technician: str | None = Query(default=None, min_length=1, max_length=40),
             c: who.Caller = who.ANYONE):
    """What happened today for the person asking, newest first (spec 134). Nobody reads another person's list (spec 138). Changes nothing."""
    who.name(conn(), c)
    if (role is not None and role != c.role) or (technician is not None and technician != c.person):
        who.refuse("That list is someone else's.")
    return feed.read(conn(), c.role, c.person)


@app.post("/api/notices/{notice_id}/done")
@one_at_a_time
def notice_done(notice_id: int = Path(ge=1, le=2**53), c: who.Caller = who.ANYONE):
    """A technician has seen a changed plan, or the manager has told a customer (spec 125). Only the person it is for marks it (spec 138)."""
    who.name(conn(), c)
    row = conn().execute("SELECT kind, who FROM notices WHERE id = ?", (notice_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="There is no such notice.")
    whose = notices.FOR.get(row["kind"], "manager")  # a moved job is its technician's, an old request the parts counter's (spec 141)
    if (c.role, c.person) != (whose, row["who"] if whose == "technician" else None):
        who.refuse("That notice is for someone else.")
    notices.done(conn(), notice_id, db.get_meta(conn(), "now_min", 0))
    return {"ok": True}


@app.post("/api/notices/{notice_id}/undo")
@one_at_a_time
def notice_undo(notice_id: int = Path(ge=1, le=2**53), c: who.Caller = who.ANYONE):
    """Open again a notice that was marked by mistake, by the person it is for (spec 145 rule 4)."""
    with conn() as day_conn:
        who.name(day_conn, c)
        row = day_conn.execute("SELECT kind, who FROM notices WHERE id = ?", (notice_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="There is no such notice.")
        whose = notices.FOR.get(row["kind"], "manager")
        if (c.role, c.person) != (whose, row["who"] if whose == "technician" else None):
            who.refuse("That notice is for someone else.")
        try:
            notices.undo(day_conn, notice_id, db.get_meta(day_conn, "now_min", 0))
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
        return {"ok": True}


class Flag(BaseModel):
    ro_id: str = Field(pattern=r"^RO-\d{1,6}$")
    what: Literal["help", "over", "more_work", "customer_ok"]
    minutes: int | None = None
    text: str = Field(default="", max_length=140)


@app.post("/api/notes/flag")
@one_at_a_time
def send_flag(body: Flag, c: who.Caller = who.only("technician")):
    """One of four things a technician says about their own job with one tap (spec 145 rules 6 to 10)."""
    text = " ".join(body.text.split())
    if body.what == "over" and body.minutes not in notices.OVER_MINUTES:
        raise HTTPException(status_code=422, detail="Say how long: 15, 30 or 60 minutes.")
    refused = guard.why(text)
    if refused:
        raise HTTPException(status_code=422, detail=refused)
    with conn() as day_conn:
        by = who.name(day_conn, c)
        day = repo.day(day_conn)
        order = next((o for o in day["orders"] if o["id"] == body.ro_id), None)
        if order is None:
            raise HTTPException(status_code=404, detail=f"There is no repair order {body.ro_id}.")
        if order["technician"] != c.person:
            who.refuse("Only the technician on this job can say that.")
        if order["status"] == "done":
            raise HTTPException(status_code=409, detail=f"{order['id']} is done.")
        if body.what == "over" and order["started_min"] is None:  # only a job under way can run over (spec 147 rule 6)
            raise HTTPException(status_code=409, detail=f"{order['id']} has not been started. A job can run over once it is under way.")
        made = notices.flag(day_conn, day["now_min"], c.person, by, order, body.what, body.minutes if body.what == "over" else None,
                            text if body.what in ("more_work", "customer_ok") else "")
        return {"notice_id": made}


@app.post("/api/notes/flag/{notice_id}/undo")
@one_at_a_time
def undo_flag(request: Request, notice_id: int = Path(ge=1, le=2**53), c: who.Caller = who.only("technician")):
    """Take back an unseen flag, as the technician who sent it."""
    with conn() as day_conn:
        by = who.name(day_conn, c)
        row = day_conn.execute("SELECT * FROM notices WHERE id = ? AND kind = ?", (notice_id, notices.FLAG)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="There is no such technician update.")
        if row["who"] != c.person:
            who.refuse("Only the technician who sent this update can take it back.")
        try:
            changed = notices.withdraw_flag(day_conn, row, db.get_meta(day_conn, "now_min", 0), by)
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
        request.state.unchanged = not changed
        return {"ok": True}


@app.post("/api/notes")
@one_at_a_time
def send_note(body: PlainNote, c: who.Caller = who.only("technician")):
    """A technician's note for the service manager, as written (spec 140 rules 1 to 4)."""
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Write the note first.")
    refused = guard.why(text)
    if refused:  # words that speak to the app are not passed on as a note either (spec 143 rule 3)
        raise HTTPException(status_code=422, detail=refused)
    with conn() as day_conn:
        by = who.name(day_conn, c)
        ro_id = intake.job_meant(day_conn, text, c.person)
        return {"notice_id": notices.note(day_conn, db.get_meta(day_conn, "now_min", 0), c.person, by, text, ro_id), "ro_id": ro_id}


@app.post("/api/photos")
@one_at_a_time
def add_photo(body: NewPhoto, c: who.Caller = who.only("technician")):
    """The technician on a job adds a photo to it (spec 140 rules 5, 6)."""
    with conn() as day_conn:
        by = who.name(day_conn, c)
        day = repo.day(day_conn)
        order = next((o for o in day["orders"] if o["id"] == body.ro_id), None)
        if order is None:
            raise HTTPException(status_code=404, detail=f"There is no repair order {body.ro_id}.")
        if order["technician"] != c.person:
            who.refuse("Only the technician on this job can add a photo to it.")
        try:
            photos.add(day_conn, order, body.image, day["now_min"], by)
        except photos.PhotoError as e:
            raise HTTPException(status_code=e.status, detail=e.message)
        return {"day": who.day_for(c, repo.day(day_conn))}


PHOTO_ID = Path(pattern=r"^[a-f0-9]{16}$")


def _photo(photo_id, c):
    """A photo and its job, for a person it may be sent to: the service manager, the parts counter and the technician on
    that job (spec 140 rule 8)."""
    who.name(conn(), c)
    row = photos.get(conn(), photo_id)
    order = next((o for o in repo.day(conn())["orders"] if o["id"] == row["ro_id"]), None) if row else None
    if order is None:
        raise HTTPException(status_code=404, detail="There is no such photo.")
    if c.role == "technician" and order["technician"] != c.person:
        who.refuse("That photo is for the people on its job.")
    return row, order


@app.get("/api/photos/{photo_id}")
@one_at_a_time
def get_photo(photo_id: str = PHOTO_ID, c: who.Caller = who.ANYONE):
    """The picture itself."""
    row, _order = _photo(photo_id, c)
    return Response(content=bytes(row["image"]), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@app.post("/api/photos/{photo_id}/read")
@one_at_a_time
def read_photo(photo_id: str = PHOTO_ID, c: who.Caller = who.ANYONE):
    """What a photo's label says and which of the job's parts it shows, for a person to confirm. Saves nothing (spec 140 rules 11 to 14)."""
    row, order = _photo(photo_id, c)
    try:
        return photos.read(conn(), row, order)
    except photos.PhotoError as e:
        raise HTTPException(status_code=e.status, detail=e.message)


def _apply_mark(say, ro_id, c):
    """Keep that a job was started or finished, said by its technician or the service manager (spec 139 rule 1)."""
    with conn() as day_conn:
        by = who.name(day_conn, c)
        day = repo.day(day_conn)
        order = next((o for o in day["orders"] if o["id"] == ro_id), None)
        if order is None:
            raise HTTPException(status_code=404, detail=f"There is no repair order {ro_id}.")
        if c.role == "technician" and order["technician"] != c.person:
            who.refuse("Only the technician on this job or the service manager can say that.")
        try:
            changed = say(day_conn, order, day["now_min"], by)
        except marks.MarkError as e:
            raise HTTPException(status_code=e.status, detail=e.message)
        if changed and say is marks.done:
            notices.job_done(day_conn, ro_id)
        return changed, {"day": who.day_for(c, repo.day(day_conn))}


def _mark(say, ro_id, request, c):
    changed, result = _apply_mark(say, ro_id, c)
    request.state.unchanged = not changed
    return result


RO_ID = Path(pattern=r"^RO-\d{1,6}$")
FLOOR = who.only("manager", "technician")  # the two who know whether a job is under way


@app.post("/api/jobs/{ro_id}/start")
@one_at_a_time
def start_job(request: Request, ro_id: str = RO_ID, c: who.Caller = FLOOR):
    """The job has been started."""
    return _save_observation(request, lambda: _apply_mark(marks.start, ro_id, c))


@app.post("/api/jobs/{ro_id}/done")
@one_at_a_time
def finish_job(request: Request, ro_id: str = RO_ID, c: who.Caller = FLOOR):
    """The job is done."""
    return _mark(marks.done, ro_id, request, c)


@app.post("/api/jobs/{ro_id}/start/undo")
@one_at_a_time
def unstart_job(request: Request, ro_id: str = RO_ID, c: who.Caller = FLOOR):
    """Take back that the job was started (spec 145 rule 1)."""
    return _mark(marks.unstart, ro_id, request, c)


@app.post("/api/jobs/{ro_id}/done/undo")
@one_at_a_time
def unfinish_job(request: Request, ro_id: str = RO_ID, c: who.Caller = FLOOR):
    """Take back that the job is done."""
    return _mark(marks.undone, ro_id, request, c)


@app.post("/api/jobs/{ro_id}/move-up")
@one_at_a_time
def move_job_up(ro_id: str = RO_ID, c: who.Caller = who.MANAGER):
    """A part came in early and the service manager moves its job up (spec 146 rules 9, 11, 12)."""
    with conn() as day_conn:
        moved = _guard(lambda: stalls.move_up(day_conn, ro_id, who.name(day_conn, c)))
        return {"moved": moved, "day": repo.day(day_conn)}


@app.post("/api/precheck/order")
@one_at_a_time
def order_precheck(body: OrderAhead | None = None, c: who.Caller = who.DESK):
    """Order every part that can arrive before its job starts and costs no more than the spending limit. The service
    manager can order the ones above it instead (spec 141 rule 7)."""
    above = bool(body and body.above_limit)
    if above and c.role != "manager":
        who.refuse("Only the service manager orders a part above the spending limit.")
    placed = precheck.order_fixes(conn(), who.name(conn(), c), above)
    return {"placed": placed, "precheck": precheck.run(conn()), "day": repo.day(conn())}


@app.post("/api/late/check", dependencies=[who.DESK])
@one_at_a_time
def check_late_part(body: LatePart):
    """A part on its way will arrive at a new time. Says whether the plan holds. Saves nothing."""
    return _guard(lambda: stalls.check_late(conn(), body.ro_id, body.part_id, body.arrives_min, body.request_id, body.request_revision))


@app.post("/api/late/replan", dependencies=[who.DESK])
@one_at_a_time
def replan_late_part(body: Replan):
    """The source slipped, said no, or has not answered: plan the day again with every source in the running."""
    return _guard(lambda: stalls.replan_late(conn(), body.ro_id, body.part_id, body.request_id, body.request_revision,
                                            body.arrives_min, body.cannot_supply, body.force_source))


@app.post("/api/requests/answer")
@one_at_a_time
def answer_request(body: Answer, request: Request, c: who.Caller = who.ANYONE):
    """Record the answer for a specific request. A late receipt may need a new work slot.
    A technician says only that a part for their own job is here (spec 138 rule 4)."""
    with conn() as day_conn:
        by = who.name(day_conn, c)
        if c.role == "technician":
            if body.answer != "received":
                who.refuse("Only the parts counter or the service manager records what a source said.")
            owner = day_conn.execute("SELECT tech_id FROM assignments WHERE ro_id = ?", (body.ro_id,)).fetchone()
            if owner is not None and owner["tech_id"] != c.person:
                who.refuse("Only the technician on this job can say its part is here.")
        changed = _guard(lambda: stalls.answer(day_conn, body.ro_id, body.part_id, body.answer, body.request_id, body.request_revision, by))
        request.state.unchanged = not changed
        return {"day": who.day_for(c, repo.day(day_conn))}


@app.post("/api/requests/receive")
@one_at_a_time
def receive_delivery(body: Delivery, request: Request, c: who.Caller = who.DESK):
    """Several ordered parts are here: a delivery, marked in one step (spec 141 rule 1)."""
    with conn() as day_conn:
        by = who.name(day_conn, c)
        items = [{"ro_id": i.ro_id, "part_id": i.part_id, "request_id": i.request_id, "revision": i.request_revision} for i in body.items]
        request.state.unchanged = not _guard(lambda: stalls.receive_many(day_conn, items, by))
        return {"day": repo.day(day_conn)}


@app.post("/api/stock/count")
@one_at_a_time
def count_stock(body: ShelfCount, request: Request, c: who.Caller = who.DESK):
    """Correct how many of a part are on the shelf (spec 141 rules 2 to 4)."""
    with conn() as day_conn:
        try:
            request.state.unchanged = not stock.count(day_conn, body.part_id, body.on_hand, who.name(day_conn, c))
        except LookupError:
            raise HTTPException(status_code=404, detail=f"The shop does not keep a part {body.part_id}.")
        return {"stock": stock.run(day_conn)}


@app.get("/api/job-types", dependencies=[who.MANAGER])
@one_at_a_time
def get_job_types():
    """The jobs the shop does, for a new repair order (spec 142)."""
    return new_order.job_types(conn())


@app.get("/api/orders/quote", dependencies=[who.MANAGER])
@one_at_a_time
def quote_order(job_code: str = Query(pattern=r"^[A-Z]{2,8}$"), promise_min: int | None = Query(default=None, ge=0, le=600)):
    """When a job of this type could be ready, and with whom. Changes nothing (spec 142 rules 1 to 4)."""
    try:
        return new_order.quote(conn(), job_code, promise_min)
    except LookupError:
        raise HTTPException(status_code=422, detail=f"The shop does not do a job {job_code}.")


@app.post("/api/orders")
@one_at_a_time
def add_order(body: NewOrder, c: who.Caller = who.MANAGER):
    """Add a repair order at the earliest free place (spec 142 rules 5 to 9)."""
    with conn() as day_conn:
        try:
            added = new_order.add(day_conn, body.customer, body.vehicle, body.job_code, body.promise_min, who.name(day_conn, c))
        except new_order.OrderError as e:
            raise HTTPException(status_code=e.status, detail=e.message)
        return {"order": added, "day": repo.day(day_conn)}


@app.post("/api/late/confirm")
@one_at_a_time
def confirm_late_part(body: LatePart, request: Request, c: who.Caller = who.DESK):
    """Record a new arrival time that the plan can absorb without changes."""
    with conn() as day_conn:
        result, changed = _guard(lambda: stalls.confirm_late(day_conn, body.ro_id, body.part_id, body.arrives_min, body.request_id, body.request_revision,
                                                             who.name(day_conn, c)))
        request.state.unchanged = not changed
        return {"result": result, "day": repo.day(day_conn)}
