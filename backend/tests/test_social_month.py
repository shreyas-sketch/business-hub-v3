"""Social media → "Write 30 posts" (the one-day event's Brand Kit + 30 posts): four parts written at once for one AI token,
no headline twice, a failed part left out, the token given back when too little comes through, images while they last.
Every business and number here is invented."""
from app.ai import v23_sales_tasks
from app.ai.provider import AIError
from app.db import db
from tests.test_v21_p0 import used_runs
from tests.v23_helpers import owner_id, v23_member


async def test_thirty_posts_for_one_token_with_their_images(client, monkeypatch):
    from app import plans
    monkeypatch.setattr(plans, "monthly_images", lambda user: 100)   # the event batch's image setting, raised
    c = await v23_member("9871300001")
    uid = await owner_id(c)
    before = (await c.get("/api/social-media")).json()            # the 7 starter posts
    runs = await used_runs(uid)
    r = await c.post("/api/social-media/write-month")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["made"] == 30 and d["images_made"] == 30
    assert await used_runs(uid) == runs + 1                         # one token, like "Write 7"
    assert len(d["posts"]) == len(before["posts"]) + 30
    heads = [p["fields"].get("headline") for p in d["posts"] if p["source"] == "ai"]
    assert len(heads) == len(set(h.lower() for h in heads)) == 30   # never the same headline twice
    assert await db().runs.count_documents({"user_id": uid, "kind": "social_month", "status": "done"}) == 1


async def test_a_failed_part_is_left_out_and_too_little_gives_the_token_back(client, monkeypatch):
    c = await v23_member("9871300002")
    uid = await owner_id(c)
    await c.get("/api/social-media")
    real = v23_sales_tasks.complete
    calls = {"n": 0}

    async def one_part_fails(system, prompt, mock, max_tokens=1200, images=None):
        calls["n"] += 1
        if "the questions customers ask" in prompt:
            raise AIError("overloaded")
        return await real(system, prompt, mock, max_tokens, images)
    monkeypatch.setattr(v23_sales_tasks, "complete", one_part_fails)
    d = (await c.post("/api/social-media/write-month")).json()
    assert d["made"] == 23                                           # 8 + 8 + 7: the other three parts
    assert calls["n"] == 4

    async def all_fail(system, prompt, mock, max_tokens=1200, images=None):
        raise AIError("overloaded")
    monkeypatch.setattr(v23_sales_tasks, "complete", all_fail)
    runs = await used_runs(uid)
    r = await c.post("/api/social-media/write-month")
    assert r.status_code == 502 and "not used" in r.json()["detail"]
    assert await used_runs(uid) == runs                              # the token was given back


async def test_posts_past_the_image_allowance_are_written_without_images(client):
    c = await v23_member("9871300003")
    d = (await c.get("/api/social-media")).json()
    left = d["images"]["left"]
    d = (await c.post("/api/social-media/write-month")).json()
    assert d["made"] == 30 and d["images_made"] == left
    assert d["images"]["left"] == 0


def test_the_four_parts_add_up_to_thirty():
    from app.routers.socialmedia import MONTH_BATCHES
    assert sum(n for n, _, _ in MONTH_BATCHES) == 30
    assert len({a for _, a, _ in MONTH_BATCHES}) == 4
