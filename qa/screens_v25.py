"""v2.5 (industry templates, coaches, super admin) check: walks the whole flow the way people would use it, on a desktop
(1366 px), takes phone (390 px) screenshots of the main pages, and checks what is stored after each step.
Invented data only (qa/seed_v25.py).

    # 1. seed: see qa/seed_v25.py
    # 2. the hub on :8000 with the same env (APP_ENV=development AI_PROVIDER=mock DB_NAME=qa25 ADMIN_PHONES=… SUPERADMIN_PHONES=…)
    QA_DB=qa25 python3 qa/screens_v25.py /tmp/shots25

Prints each check, and writes report.json (checks, problems, screenshots) next to the screenshots.
"""
import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

BASE = "http://localhost:8000"
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots25"
QA_DB = os.environ.get("QA_DB", "")
QA_MONGO = os.environ.get("MONGO_URL", "mongodb://127.0.0.1:27017")
NEW, KAVERI, COACH, SUPER, DEV = "9820000025", "9820000007", "9800700001", "9999900000", "9999900001"
SIZES = {"desktop": {"width": 1366, "height": 900}, "phone": {"width": 390, "height": 844}}
passed: list[str] = []
problems: list[str] = []
shots: list[str] = []


def check(ok, what):
    (passed if ok else problems).append(what)
    print(("  ok   " if ok else "  FAIL ") + what)


def watch(page, label):
    page.on("pageerror", lambda e: problems.append(f"[{label}] page error: {e}"))
    page.on("console", lambda m: m.type == "error" and not re.search(r"status of (400|401|402|403|404|409|429)|fonts\.g", m.text)
            and problems.append(f"[{label}] console: {m.text[:200]}"))
    page.on("response", lambda r: r.status >= 500 and problems.append(f"[{label}] {r.status} {r.url}"))
    page.on("dialog", lambda d: d.accept())


def login(page, phone):
    page.context.clear_cookies()
    page.goto(f"{BASE}/login")
    page.fill("input[inputmode=tel]", phone)
    page.click("button:has-text('Send code')")
    page.wait_for_selector(".prompt")
    code = re.search(r"(\d{6})", page.inner_text(".prompt")).group(1)
    page.fill("input[autocomplete=one-time-code]", code)
    page.click("button:has-text('Log in')")
    page.wait_for_timeout(1500)


def shot(page, size, name, full=True):
    page.wait_for_timeout(500)
    wide = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    if wide > 1:
        problems.append(f"[{size}] {name}: the page scrolls sideways by {wide}px")
    fn = f"{size}_{name}.png"
    page.screenshot(path=f"{OUT}/{fn}", full_page=full)
    shots.append(fn)


def api(page, method, path, body=None):
    return page.evaluate("""([m, p, b]) => fetch('/api' + p, {method: m, credentials: 'include',
        headers: b ? {'content-type': 'application/json'} : {}, body: b ? JSON.stringify(b) : undefined})
        .then(async r => ({status: r.status, body: await r.json().catch(() => null)}))""", [method, path, body])


def step(name, fn):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        problems.append(f"{name}: {type(e).__name__}: {str(e)[:300]}")
        print(f"  FAIL {name}: {type(e).__name__}: {str(e)[:200]}")


def db():
    from pymongo import MongoClient
    return MongoClient(QA_MONGO)[QA_DB] if QA_DB else None


def go(page, path, wait=1500):
    page.goto(f"{BASE}{path}")
    page.wait_for_timeout(wait)


def flow(page):
    S = "desktop"
    state = {}

    def owner_picks():
        login(page, NEW)
        go(page, "/templates")
        check(page.locator("text=Pick your industry").count() > 0, "a new owner sees “Pick your industry”")
        page.fill("input[placeholder^='Type to search']", "manufact")
        page.select_option("select[aria-label=Industry]", "manufacturing")
        page.click("button:has-text('Save my industry')")
        page.wait_for_timeout(1200)
        check(page.locator("text=Waiting for your coach").count() > 0, "after picking, the owner waits for the go-ahead (they can't open it)")
        shot(page, S, "01_owner_templates_waiting")
        r = api(page, "POST", "/templates/knowledge/use", {})
        check(r["status"] == 400, "the owner can't use a template before the go-ahead")
        go(page, "/knowledge")
        check(page.locator(".tp-line").count() == 1, "the Knowledge Hub shows the waiting line, not the template")
        state["uid"] = api(page, "GET", "/me")["body"]["user"]["id"]
    step("owner picks the industry", owner_picks)

    def developer_admin():
        login(page, DEV)
        me = api(page, "GET", "/me")["body"]
        check(me["user"]["level"] == "admin", "the developer number is an admin, not a super admin")
        go(page, "/admin/templates")
        check(page.locator("text=Editing templates and making them live is for super admins").count() > 0, "an admin sees the library but can't edit it")
        r = api(page, "POST", "/admin/templates/manufacturing/live", {"on": True})
        check(r["status"] == 403, "an admin can't make an industry live")
        r = api(page, "PATCH", "/admin/config/plans/lite", {"price_minor": 100})
        check(r["status"] == 403, "an admin can't change prices")
        go(page, "/admin/coaches")
        check(page.locator("text=Invented Coach").count() > 0, "an admin sees the coaches")
    step("the developer admin", developer_admin)

    def super_admin():
        login(page, SUPER)
        go(page, "/admin/templates")
        check(page.locator("text=0 of 53 industries").count() > 0, "the library lists 53 industries, none live yet")
        shot(page, S, "02_admin_library")
        go(page, "/admin/templates/funeral", 2000)
        check(page.locator("text=Special rules").count() > 0, "Funeral shows its special rules")
        check(page.locator("button:has-text('Make live')").is_disabled(), "Funeral can't go live without the name of who checked it")
        shot(page, S, "03_admin_funeral_special")
        go(page, "/admin/templates/manufacturing", 2000)
        check(page.locator(".tp-feature").count() == 19, "the Manufacturing preview shows all 19 templates")
        shot(page, S, "04_admin_manufacturing_preview")
        page.click("button:has-text('Make live')")
        page.wait_for_timeout(1200)
        check(page.locator("text=Back to draft").count() > 0, "the super admin made Manufacturing live")
        # edit the words of one template, then go back to the written one
        blk = page.locator(".tp-feature", has=page.locator("b", has_text=re.compile("^Lead Response$")))
        blk.locator("button:has-text('Edit the words')").click()
        blk.locator("input[aria-label=what]").fill("a free sample check")
        blk.locator("button:has-text('Save for every business model')").click()
        page.wait_for_timeout(1200)
        check(blk.locator("text=a free sample check").count() > 0, "a super admin can change a template's words")
        shot(page, S, "05_admin_edited_template", full=False)
        blk.locator("button:has-text('Back to the written one')").click()
        page.wait_for_timeout(1000)
        check(blk.locator("text=a free sample check").count() == 0, "and put the written one back")
        go(page, "/admin/coaches")
        page.click("button:has-text('Clients')")
        page.wait_for_timeout(1000)
        shot(page, S, "06_admin_coaches")
    step("the super admin", super_admin)

    def coach():
        login(page, COACH)
        check("/coach" in page.url, "a coach lands on their clients")
        shot(page, S, "07_coach_clients")
        check(page.locator("tbody tr").count() == 2, "the coach sees only their 2 clients")
        page.click("text=Invented Precision Works")
        page.wait_for_timeout(1500)
        shot(page, S, "08_coach_client_before")
        page.click("button:has-text('Give the go-ahead')")
        page.wait_for_timeout(1500)
        check(page.locator("text=The templates are open").count() > 0, "the coach gave the go-ahead")
        page.fill("textarea[aria-label='New note']", "Fill your prices in the Knowledge Hub before Thursday's call.")
        page.click("button:has-text('Save the note')")
        page.wait_for_timeout(800)
        # into the client's hub
        page.click("button:has-text('Open their hub')")
        page.wait_for_timeout(2000)
        check(page.locator(".tp-view").count() == 1, "in the client's hub, the coach sees the coach-view banner")
        go(page, "/knowledge", 2000)
        card = page.locator(".tp-card")
        check(card.count() == 1, "the Knowledge Hub shows the template card")
        card.locator("button:has-text('Preview')").click()
        page.wait_for_timeout(600)
        shot(page, S, "09_coach_in_hub_knowledge_preview")
        card.locator(".tp-check").first.click()
        card.locator("button:has-text('Use this template')").click()
        page.wait_for_timeout(1500)
        check(page.locator(".tp-card.used").count() == 1, "the coach used the Knowledge template for the owner")
        go(page, "/website", 2500)
        page.locator(".tp-card button:has-text('Preview')").click()
        page.wait_for_timeout(600)
        page.locator(".tp-card button:has-text('Use this template')").click()
        page.wait_for_timeout(2000)
        shot(page, S, "10_coach_website_template_used")
        go(page, "/quotes", 2000)
        page.locator(".tp-card button:has-text('Preview')").click()
        page.wait_for_timeout(500)
        page.locator(".tp-card button:has-text('Use this template')").click()
        page.wait_for_timeout(1500)
        # what a coach can't do in the hub
        for m, p, b, what in [("POST", "/money", {"customer": "Invented Buyer", "amount": 1000, "due_date": "2026-12-15"}, "add money owed"),
                              ("POST", "/crm/deals", {"name": "Invented Buyer", "phone": "98111 30001"}, "add a contact"),
                              ("POST", "/billing/checkout", {"tier": "growth"}, "change the plan"),
                              ("POST", "/site/publish", None, "publish the website")]:
            r = api(page, m, p, b)
            check(r["status"] == 403, f"in the client's hub a coach can't {what}")
        page.click("button:has-text('Back to my clients')")
        page.wait_for_timeout(1500)
        check("/coach/clients/" in page.url and page.locator(".tp-view").count() == 0, "“Back to my clients” leaves the client's hub")
        shot(page, S, "11_coach_client_after")
        r = api(page, "GET", f"/coach/clients/{state.get('uid')}")
        check(r["status"] == 200 and len(r["body"]["templates"]["changes"]) >= 3, "every coach change is in the client's change log")
    step("the coach", coach)

    def owner_after():
        login(page, NEW)
        me = api(page, "GET", "/me")["body"]
        check(any("made changes in your hub" in n["text"] for n in me["notices"]), "the owner was told their coach made changes")
        go(page, "/templates", 2000)
        check(page.locator("text=Fill your prices in the Knowledge Hub").count() > 0, "the owner sees the coach's note")
        check(page.locator("text=Changed by your coach").count() > 0, "the owner sees what their coach changed")
        shot(page, S, "12_owner_templates_after")
        go(page, "/knowledge", 2000)
        check(page.locator(".tp-card.used").count() == 1 and page.locator("text=by your coach").count() > 0, "the Knowledge card says it was used by the coach")
        shot(page, S, "13_owner_knowledge_used_by_coach", full=False)
        go(page, "/quotes", 2000)
        page.click("button:has-text('Saved items')")
        page.wait_for_timeout(1200)
        check(page.locator("text=Suggested, please check").count() >= 1, "template items arrive with “Suggested, please check”")
        shot(page, S, "14_owner_saved_items")
        page.locator(".tp-item button:has-text('Confirm the code')").first.click()
        page.wait_for_timeout(1200)
        check(page.locator("text=Code confirmed").count() == 1, "the owner confirmed one HSN/SAC code")
        go(page, "/company-brain", 1500)
        check(page.locator(".tp-line, .tp-card").count() >= 1, "Company Brain shows its template line")
        shot(page, S, "15_owner_company_brain", full=False)
        go(page, "/win-back", 1500)
        check(page.locator(".tp-line:has-text('Upgrade to use')").count() == 1, "Win-Back (not in Membership) shows its template as “Upgrade to use”")
        shot(page, S, "16_owner_winback_upgrade", full=False)
        card = page.locator(".tp-card")
        if card.count():
            card.locator("button:has-text('Preview')").click()
            page.wait_for_timeout(500)
            shot(page, S, "16b_owner_winback_pick_offer", full=False)
        go(page, "/compliance", 1500)
        if page.locator("button:has-text('Skip for now')").count():      # the page's own first-time setup
            page.click("button:has-text('Skip for now')")
            page.wait_for_timeout(800)
        if page.locator(".tp-card").count():
            page.locator(".tp-card button:has-text('Preview')").click()
            page.wait_for_timeout(500)
            shot(page, S, "17_owner_compliance_tick", full=False)
        if QA_DB:
            d = db()
            uid = state.get("uid")
            q = d.quote_settings.find_one({"_id": uid}) or {}
            items = q.get("saved_items") or []
            check(len(items) >= 3 and sum(1 for i in items if i.get("hsn_confirmed")) == 1, "stored: saved items, exactly one code confirmed (by the owner)")
            b = d.businesses.find_one({"owner_id": uid}) or {}
            check(len(b.get("offers") or []) >= 4 and "[add" not in str(b.get("offers")), "stored: the Knowledge Hub offers, with no blanks")
            check(d.audit_log.count_documents({"client": uid}) >= 4, "stored: the audit log of the coach's actions")
            site = d.sites.find_one({"owner_id": uid}) or {}
            check(site.get("status") != "live", "stored: the website template made a draft, never published it")
        # the owner undoes the coach's website change
        go(page, "/website", 2500)
        u = page.locator(".tp-card button:has-text('Undo')")
        if u.count():
            u.click()
            page.wait_for_timeout(1500)
            check(page.locator(".tp-card.used").count() == 0, "the owner can undo a template their coach used")
    step("the owner afterwards", owner_after)


def phone_shots(page):
    S = "phone"
    login(page, NEW)
    for path, name in [("/templates", "01_owner_templates"), ("/knowledge", "02_owner_knowledge"), ("/quotes", "03_owner_quotes")]:
        go(page, path, 2000)
        if name == "03_owner_quotes":
            page.click("button:has-text('Saved items')")
            page.wait_for_timeout(1000)
        shot(page, S, name)
    login(page, COACH)
    shot(page, S, "04_coach_clients")
    page.click("text=Kaveri Home Appliances")
    page.wait_for_timeout(1500)
    shot(page, S, "05_coach_client_waiting")
    page.click("button:has-text('Open their hub')")
    page.wait_for_timeout(2000)
    shot(page, S, "06_coach_view_banner", full=False)
    page.click("button:has-text('Back to my clients')")
    page.wait_for_timeout(1000)
    login(page, SUPER)
    go(page, "/admin/templates", 2000)
    shot(page, S, "07_admin_library", full=False)
    go(page, "/admin/templates/manufacturing", 2000)
    shot(page, S, "08_admin_preview", full=False)


def main():
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for size, vp in SIZES.items():
            ctx = b.new_context(viewport=vp, device_scale_factor=1)
            page = ctx.new_page()
            watch(page, size)
            print(f"— {size}")
            if size == "desktop":
                flow(page)
            else:
                step("phone screenshots", lambda: phone_shots(page))
            ctx.close()
        b.close()
    json.dump({"passed": passed, "problems": problems, "screenshots": shots}, open(f"{OUT}/report.json", "w"), indent=2)
    print(f"\n{len(passed)} passed, {len(problems)} problems, {len(shots)} screenshots")
    for x in problems:
        print("  -", x)


if __name__ == "__main__":
    main()
