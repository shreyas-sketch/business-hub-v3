"""Fixes from the 22 Dec 2026 QA round: the "Built free" badge comes off when a member pays, also on a hub set up before the fix."""
from datetime import timedelta

from app import plans, v23
from app.db import db, now
from tests.conftest import go_live, login


async def _badge(client, slug: str) -> tuple[bool, bool]:
    page = (await client.get(f"/s/{slug}")).text
    return "Built free with" in page, (await client.get("/api/site")).json()["badge"]


async def test_the_badge_comes_off_a_paying_members_website_only(client):
    await login(client, "9827300010")
    slug = (await go_live(client))["slug"]
    await v23.apply("test")
    user = {"phone": {"$regex": "9827300010$"}}
    assert await _badge(client, slug) == (True, True)                          # free
    await db().users.update_one(user, {"$set": {"welcome": {"on": True, "at": now()}}})
    assert await _badge(client, slug) == (True, True)                          # the full hub given at signup is not a payment
    await db().users.update_one(user, {"$set": {"access": {"lite": now() + timedelta(days=30)}}})
    assert await _badge(client, slug) == (False, False)                        # paid
    await db().users.update_one(user, {"$set": {"access": {"lite": now() - timedelta(days=1)}}})
    assert await _badge(client, slug) == (True, True)                          # and back when the membership ends


async def test_a_hub_set_up_before_the_fix_is_put_right_once(client):
    await v23.apply("test")
    await db().config.update_one({"_id": "features"}, {"$set": {"overrides.badge_off": {"on": False, "show": False}}})   # as the old setup left it
    await plans.load(force=True)
    assert not plans.META["badge_off"]["on"]
    await v23.apply_once()
    assert plans.META["badge_off"]["on"] and not plans.META["badge_off"]["show"]
    # after that, the admin's own choice stays
    await db().config.update_one({"_id": "features"}, {"$set": {"overrides.badge_off": {"on": False}}})
    await v23.apply_once()
    await plans.load(force=True)
    assert not plans.META["badge_off"]["on"]


async def test_an_admins_own_switch_is_kept(client):
    await v23.apply("test")
    await db().config.update_one({"_id": "features"}, {"$set": {"overrides.badge_off": {"on": False}}})
    await db().config_changes.insert_one({"_id": "x", "at": now(), "kind": "feature", "target": "badge_off"})
    await v23.apply_once()
    await plans.load(force=True)
    assert not plans.META["badge_off"]["on"]
