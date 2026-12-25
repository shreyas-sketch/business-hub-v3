"""OwnerDesk — FastAPI entry point. Serves the API, member websites and the built React app."""
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import plans
from .config import settings
from .db import connect, ensure_indexes
from . import auto_quote, employz_import, files as files_store, mailer, razorpay_invoices  # noqa: F401  (auto_quote registers its agents)
from .routers import (admin, admin_config, agents, auth, bankreader, billing, brandkit, cashflow, competitors, leadresponse, reputation, winback, compliance, dashboard, day1, desk, event, followups, domains, growth, hooks, hub, inquiries, gateway, kits, knowledge, leadideas, sitemagnets, membership, money,
                      expenses, gstsetaside, moneyinsights, office, onboard, program, public, recordings, rhythm, social, sopset, team, tools, workforce)
from .routers import audit, brochures, crm, employz as employz_router, expenseai, inputs, keyperson, multiplier, onboarding as onboarding_admin, reports, socialmedia, tenders
from .routers import aiteam, callcoach, dealfill, leadbrief, profitnote, prospects
from .routers import access_codes, catchup, coach as coach_router, templates as templates_router, signup_form as signup_form_router
from . import backoffice, blueprint, shared_reply, templates_engine, wa_delivery
from . import growth_core
from .sites import rewrite_to_site, slug_from_host
from .security import optional_user

FEATURE_ROUTERS = (kits, membership, team, billing, agents, money, office, recordings, admin_config, onboard, tools, rhythm,
                   program, desk, growth, hooks, workforce, domains, day1, knowledge, compliance, cashflow, followups, brandkit, sopset, social, leadideas, dashboard, inquiries, gateway, sitemagnets, event, expenses, moneyinsights, gstsetaside, bankreader, competitors, reputation, winback, leadresponse)
# v2.3 (OwnerDesk): each module has `router`, and may have `admin` (admin pages) and `public` (no login) routers too
V23_ROUTERS = (audit, crm, keyperson, brochures, socialmedia, multiplier, expenseai, inputs, onboarding_admin, employz_router, tenders)
# v2.4: the growth features (same shape as V23_ROUTERS)
V24_ROUTERS = (prospects, leadbrief, dealfill, callcoach, aiteam, profitnote)
# v2.5: industry templates, coaches and super admin (included before the others: /api/quotes/saved-items must win over /api/quotes/{id})
V25_ROUTERS = (templates_router, coach_router, signup_form_router, access_codes, catchup)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    connect()
    await ensure_indexes()
    # every module's indexes at once (one after another took several seconds on a fresh database)
    await asyncio.gather(*(module.ensure_indexes() for module in (*FEATURE_ROUTERS, *V23_ROUTERS, *V24_ROUTERS, growth_core, backoffice, templates_engine, files_store, mailer,
                                                                  employz_import, razorpay_invoices, blueprint, wa_delivery, shared_reply)
                           if hasattr(module, "ensure_indexes")))
    await plans.load(force=True)
    if settings.env != "test" and settings.v23_auto_apply:   # the first start on v2.3 switches the hub to the OwnerDesk setup (once; tests apply it themselves)
        from . import v23
        await v23.apply_once()
        from . import v24
        await v24.apply_once()
    scheduler_task = day1_task = event_task = None
    if settings.run_scheduler and settings.env != "test":
        from .agents import scheduler
        scheduler_task = asyncio.create_task(scheduler.loop())
    if settings.env != "test":   # the Day-1 report queue (tests build reports with day1_runs.drain())
        from . import day1_runs
        day1_task = asyncio.create_task(day1_runs.loop())
        from . import event as event_packs   # the live event pack queue (tests build packs with event.drain())
        event_task = asyncio.create_task(event_packs.loop())
    yield
    for task in (scheduler_task, day1_task, event_task):
        if task:
            task.cancel()


app = FastAPI(title=settings.program_name, lifespan=lifespan, docs_url=None if settings.production else "/api/docs", redoc_url=None,
              openapi_url=None if settings.production else "/openapi.json")


@app.middleware("http")
async def hosts(request: Request, call_next):
    """The admin's plan changes are picked up here, and requests that arrive on a member website's address
    (<name>.SITES_DOMAIN or an owner's own domain) are answered by that website only."""
    await plans.load()
    host = (request.headers.get("host") or "").split(":")[0].lower().rstrip(".")
    if host and host not in (settings.app_host, "localhost", "127.0.0.1", "testserver"):
        slug = slug_from_host(host)
        if slug:
            if not rewrite_to_site(request.scope, slug):
                return public.not_found()
            return await call_next(request)
        result = await domains.own_domain(request, host)
        if result is not None:
            if isinstance(result, str):
                if not rewrite_to_site(request.scope, result):
                    return public.not_found()
                return await call_next(request)
            return result
    return await call_next(request)


@app.middleware("http")
async def view_changes(request: Request, call_next):
    """v2.5: a coach's or the team's change in a client's hub is logged, and the owner told, only if it went through."""
    response = await call_next(request)
    pending = getattr(request.state, "view_change", None)
    if pending and response.status_code < 400:
        await backoffice.record_view_change(pending)
    return response


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return response


app.include_router(auth.router)
app.include_router(hub.router)
app.include_router(admin.router)
app.include_router(reports.router)
app.include_router(public.router)
for _module in V25_ROUTERS:
    app.include_router(_module.router)
for _module in FEATURE_ROUTERS:
    app.include_router(_module.router)
app.include_router(day1.admin)
app.include_router(access_codes.admin)
app.include_router(event.admin)
app.include_router(compliance.admin)
app.include_router(dashboard.admin)
for _module in (*V23_ROUTERS, *V24_ROUTERS):
    app.include_router(_module.router)
    for _extra in ("admin", "public"):
        if hasattr(_module, _extra):
            app.include_router(getattr(_module, _extra))

if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/membership", include_in_schema=False)
@app.get("/membership/", include_in_schema=False)
async def membership_page():
    """The Membership sales and checkout page: a standalone page (frontend/public/membership.html) that pays on Razorpay links."""
    page = DIST / "membership.html"
    if page.exists():
        return FileResponse(page, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm install && npm run build"}, status_code=503)


@app.get("/breakthrough", include_in_schema=False)
@app.get("/breakthrough/", include_in_schema=False)
async def breakthrough_page():
    """The AI Business Breakthrough 2027 sales page: a standalone page (frontend/public/breakthrough.html) that pays on a Razorpay link."""
    page = DIST / "breakthrough.html"
    if page.exists():
        return FileResponse(page, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm install && npm run build"}, status_code=503)


@app.get("/overview", include_in_schema=False)
@app.get("/overview/", include_in_schema=False)
async def overview_page():
    """The OwnerDesk overview: a standalone marketing page (frontend/public/overview.html) to share with potential clients."""
    page = DIST / "overview.html"
    if page.exists():
        return FileResponse(page, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm install && npm run build"}, status_code=503)


@app.get("/", include_in_schema=False)
async def home_page(request: Request):
    """ownerdesk.io itself: the marketing page (frontend/public/overview.html) for visitors. Anyone signed in, and anyone
    arriving on an attribution link (?ref= / ?src= / ?c=, which the app's landing page remembers), gets the app as before."""
    page = DIST / "overview.html"
    if page.exists() and not ({"ref", "src", "c"} & set(request.query_params)) and not await optional_user(request):
        return FileResponse(page, headers={"Cache-Control": "no-cache"})
    return await spa("")


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    file = DIST / path
    if path and file.is_file() and DIST in file.resolve().parents:
        return FileResponse(file)
    index = DIST / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm install && npm run build"}, status_code=503)
