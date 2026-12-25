import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ago, api } from "../api.js";
import { Busy, Copy, Field, FormError, Modal, Sheet, Switch, useHub, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill } from "../v2.jsx";
import "./admin.css";
import "./event.css";

/* Admin → Live event: open the link, set its caps and how long Membership features stay open, show the QR on the projector,
   and the speaker's live numbers — how many packs are built and saved, and how many people have done each demo. */

const AREAS = [["lead", "Lead"], ["sales", "Sales"], ["brand", "Brand"], ["operations", "Operations"], ["conversion", "Conversion"], ["data", "Data"]];
const STATUS = { queued: ["Waiting", "off"], rules: ["Reading", "warn"], ai_queued: ["Waiting for AI", "off"], ai: ["Writing", "warn"], done: ["Ready", "on"], failed: ["Failed", "warn"] };

function Preset() {
  const { toast, me } = useHub();
  const [s, reload] = useLoad("/admin/config/presets/membership-v22");
  if (!s || me?.ui?.menu === "engines") return null;   // v2.3: the OwnerDesk setup has already placed every feature
  return (
    <div className={`panel ${s.applied ? "" : "active"}`}>
      <div className="row between">
        <div className="stack" style={{ gap: 4 }}>
          <span className="label">Before the event · features in Membership</span>
          <span className="small">{s.applied ? "Done. Members get every feature in the guide, the funnel leak finder and the follow-ups." : "The ₹1,999 Membership promises these; today they sit in higher plans:"}</span>
          {!s.applied && <span className="small muted">{s.features.filter((f) => f.above_membership).map((f) => f.label).join(", ")}</span>}
        </div>
        {s.applied ? <Pill kind="on">Applied</Pill> : (
          <Busy className="btn primary" run={async () => { const r = await api("/admin/config/presets/membership-v22", { method: "POST" }); toast(`Moved ${r.moved.length} into Membership`); reload(); }}>
            Move them into Membership
          </Busy>
        )}
      </div>
      {s.applied && <p className="small muted">Undo one at a time from <Link to="/admin/features">Features &amp; plans</Link> → Reset to default.</p>}
    </div>
  );
}

/** For the event only: the agents above Membership, in one tap, and back again afterwards. */
function Extras() {
  const { toast, me } = useHub();
  const [s, reload] = useLoad("/admin/config/presets/event-extras");
  if (!s) return null;
  const tier = (t) => me?.tiers?.[t]?.name || t;
  const above = s.features.filter((f) => f.above_membership);
  return (
    <div className="panel">
      <div className="row between">
        <div className="stack" style={{ gap: 4 }}>
          <span className="label">For the event · extras in Membership</span>
          <span className="small">{s.applied
            ? "Every Membership account has Win-Back, Content & company research, WhatsApp chats and Lead Response — paying members too, until you move them back."
            : "Give every pack made in the room these too. They sit in higher plans today, so paying members on Membership get them as well while they're moved:"}</span>
          {!s.applied && <span className="small muted">{above.map((f) => `${f.label} (${tier(f.tier)})`).join(", ")}</span>}
          <span className="small muted">On Membership, WhatsApp AI replies and the instant reply stay off until each owner switches them on. Each owner still connects their own WhatsApp number.</span>
        </div>
        {s.applied
          ? <Busy className="btn sm ghost" run={async () => { const r = await api("/admin/config/presets/event-extras/undo", { method: "POST" }); toast(`Moved ${r.moved_back.length} back to their plans`); reload(); }}>Move them back</Busy>
          : <Busy className="btn primary" run={async () => { const r = await api("/admin/config/presets/event-extras", { method: "POST" }); toast(`Moved ${r.moved.length} into Membership`); reload(); }}>Move them into Membership</Busy>}
      </div>
    </div>
  );
}

/** The automatic WhatsApp reply on every attendee's page, from one connected number (shared_reply.py). Only an account whose
    number is connected with an instant reply template can be chosen; the super admin switches it. */
function SharedReply() {
  const { toast } = useHub();
  const [s, reload] = useLoad("/admin/event/shared-reply");
  const [phone, setPhone] = useState(null);
  const [err, setErr] = useState("");
  if (!s) return null;
  const to = phone ?? s.phone;
  const save = async (on) => {
    setErr("");
    await api("/admin/event/shared-reply", { method: "PUT", body: { on, phone: to } });
    toast(on ? "On. Every attendee's page now replies on WhatsApp." : "Off. Only pages with their own connected number reply.");
    setPhone(null); reload();
  };
  return (
    <div className={`panel ${s.on ? "active" : ""}`}>
      <div className="row between">
        <div className="stack" style={{ gap: 4 }}>
          <span className="label">Automatic WhatsApp reply on every attendee's page</span>
          <span className="small">{s.on
            ? `On. An inquiry on any attendee's page is answered at once from ${s.business || s.phone}'s WhatsApp number, with the attendee's business name in it.`
            : "Off. Only pages whose owner connected their own WhatsApp number reply on their own."}</span>
          <span className="small muted">For attendees whose access code is open. {s.sent_today} sent and {s.failed_today} failed in the last 24 hours.</span>
          {s.problem && <span className="small" role="alert">{s.problem}</span>}
        </div>
        <Pill kind={s.on ? "on" : "off"}>{s.on ? "On" : "Off"}</Pill>
      </div>
      <div className="row" style={{ flexWrap: "wrap" }}>
        <Field label="Send from this account's WhatsApp" hint="The account's login number. Its WhatsApp must be connected."><input className="input" inputMode="tel" maxLength={18} value={to} onChange={(e) => setPhone(e.target.value)} /></Field>
        <Busy className="btn sm primary" disabled={!to.trim() || (s.on && to === s.phone)} onError={setErr} run={() => save(true)}>{s.on ? "Change the number" : "Switch on"}</Busy>
        {s.on && <Busy className="btn sm ghost" onError={setErr} run={() => save(false)}>Switch off</Busy>}
      </div>
      <FormError msg={err} />
    </div>
  );
}

/** The link and its QR are built from APP_URL. If that names another site (the v2 hub, an old domain), a scan lands there,
    not on this hub's event page: say so before the room scans it. */
function WrongAddress({ link }) {
  let u;
  try { u = new URL(link); } catch { return null; }
  if (u.host === window.location.host && u.pathname === "/event") return null;
  return (
    <p className="form-err" role="alert">
      This link and its QR open <b>{u.host}{u.pathname}</b>, not this hub's event page (<b>{window.location.host}/event</b>), so a scan
      won't reach this event. Set <span className="mono">APP_URL=https://{window.location.host}</span> in Railway → Variables (or delete it),
      then reopen this page.
    </p>
  );
}

function Settings({ e, reload }) {
  const { toast } = useHub();
  const [f, setF] = useState({ open: e.open, ai: e.ai, pack_cap: e.pack_cap, ai_cap: e.ai_cap, trial_until: e.trial_until || "", tokens: e.tokens, images: e.images, join_code: e.join_code || "" });
  const [err, setErr] = useState("");
  return (
    <div className="stack">
      <div className="row" style={{ gap: 24 }}>
        <Switch checked={f.open} label="Link open" onChange={(v) => setF({ ...f, open: v })} />
        <Switch checked={f.ai} label="AI before login" onChange={(v) => setF({ ...f, ai: v })} />
      </div>
      <div className="ev-settings">
        <Field label="Packs, at most"><input className="input" type="number" min={1} max={20000} value={f.pack_cap} onChange={(x) => setF({ ...f, pack_cap: x.target.value })} /></Field>
        <Field label="Packs with AI, at most"><input className="input" type="number" min={0} max={20000} value={f.ai_cap} onChange={(x) => setF({ ...f, ai_cap: x.target.value })} /></Field>
        <Field label="Membership features open until" hint="The last day of the event. Empty: open until you press End access.">
          <input className="input" type="date" value={f.trial_until} onChange={(x) => setF({ ...f, trial_until: x.target.value })} />
        </Field>
        <Field label="AI tokens per attendee" hint="For the whole event."><input className="input" type="number" min={1} max={10000} value={f.tokens} onChange={(x) => setF({ ...f, tokens: x.target.value })} /></Field>
        <Field label="Social images per attendee" hint="Paid members get 30 a month."><input className="input" type="number" min={0} max={1000} value={f.images} onChange={(x) => setF({ ...f, images: x.target.value })} /></Field>
        <Field label="Open the hub on joining, with this access code" hint="Nobody makes a pack or types a code. Empty: they do both."><input className="input mono" maxLength={40} value={f.join_code} onChange={(x) => setF({ ...f, join_code: x.target.value })} /></Field>
      </div>
      <FormError msg={err} />
      <div className="row">
        <Busy className="btn primary" onError={setErr} run={async () => {
          await api(`/admin/event/${e.code}`, { method: "PUT", body: { open: f.open, ai: f.ai, pack_cap: Number(f.pack_cap), ai_cap: Number(f.ai_cap), trial_until: f.trial_until || null,
            tokens: Number(f.tokens) || null, images: f.images === "" ? null : Number(f.images), join_code: f.join_code } });
          toast(f.open ? "Saved. The link is open." : "Saved. The link is closed."); reload();
        }}>Save</Busy>
        <span className="small muted">Built so far: {e.counters.packs} packs, {e.counters.ai} with AI.</span>
      </div>
    </div>
  );
}

/* The 3-Day set: owners who sign up from this cohort's links (the join link or the event link) up to the day set here get only
   the pages marked "In the 3-Day set" in Features & plans, until they pay. The L0 starter and other signups aren't touched. */
function ThreeDay({ e, reload }) {
  const { toast } = useHub();
  const [until, setUntil] = useState(e.threeday_until || "");
  const [err, setErr] = useState("");
  const save = async (v) => {
    await api(`/admin/event/${e.code}/threeday`, { method: "POST", body: { until: v || null } });
    toast(v ? `Signups from this cohort's links until ${v} get only the 3-Day pages.` : "Signups from this cohort's links get what every new signup gets again.");
    reload();
  };
  return (
    <div className="panel stack">
      <div className="stack" style={{ gap: 4 }}>
        <span className="label">3-Day pages · for people who sign up from this cohort's links</span>
        <span className="small muted">{e.threeday_until
          ? `On: new signups from the join link or the event link until ${e.threeday_until} get only the pages marked 3-Day in Features & plans. Owners who already had an account keep what they have.`
          : "Off: signups from these links get what every new signup gets (Admin → Onboarding). The L0 starter isn't affected either way."}</span>
      </div>
      <div className="row" style={{ flexWrap: "wrap" }}>
        <Field label="Last day to sign up for the 3-Day pages">
          <input className="input" type="date" value={until} onChange={(x) => setUntil(x.target.value)} />
        </Field>
        <Busy className="btn sm primary" onError={setErr} disabled={!until || until === e.threeday_until} run={() => save(until)}>{e.threeday_until ? "Save" : "Switch on"}</Busy>
        {e.threeday_until && <Busy className="btn sm ghost" onError={setErr} run={async () => { await save(null); setUntil(""); }}>Switch off</Busy>}
      </div>
      <FormError msg={err} />
      <span className="small muted">Join link: <span className="mono">{e.join_link}</span> <Copy text={e.join_link} label="Copy" /></span>
    </div>
  );
}

const DAYS = [[0, "Not started", "Nothing open yet"], [1, "Day 1", "Lead + Sales"], [2, "Day 2", "+ Conversion + Operations"], [3, "Day 3", "+ Brand + Data"]];

/* v2.3: which engines the room has open. Attendees on the event's access see later engines locked with their day; paying
   members have everything. Ending access closes it for everyone who hasn't paid (their work stays). */
function EventDay({ e, reload }) {
  const { toast } = useHub();
  return (
    <div className="panel">
      <div className="stack" style={{ gap: 4 }}>
        <span className="label">Event day · which engines are open</span>
        <span className="small muted">{e.day == null ? "Not set: everything is open to attendees. Pick Day 1 before the room starts." : `Open now: ${DAYS[e.day][2]}.`}</span>
      </div>
      <div className="row" style={{ flexWrap: "wrap" }}>
        {DAYS.map(([d, label, what]) => (
          <Busy key={d} className={`btn sm ${e.day === d ? "primary" : "ghost"}`} run={async () => {
            await api(`/admin/event/${e.code}/day`, { method: "POST", body: { day: d } }); toast(`${label}: ${what}`); reload();
          }}>{label}</Busy>
        ))}
      </div>
      <hr className="rule" />
      <div className="row between" style={{ flexWrap: "wrap" }}>
        <span className="small muted">{e.ended_at ? `Event access ended ${ago(e.ended_at)}.` : "At the end of Day 3: close the event's access for everyone who hasn't paid. Their work stays in their hub."}</span>
        <Busy className="btn sm ghost" run={async () => {
          if (!window.confirm("End event access now for everyone who hasn't paid? Paying members keep everything. This also closes the event link.")) return;
          const r = await api(`/admin/event/${e.code}/end-access`, { method: "POST" }); toast(`Ended for ${r.ended} attendee${r.ended === 1 ? "" : "s"}`); reload();
        }}>End event access</Busy>
      </div>
    </div>
  );
}

/* After a one-day event: attendees who finished all six engines keep OwnerDesk for 7 more days, everyone else until midnight
   on the event day. Saved once, it applies by itself at the time set here and again at 23:45 for late finishers
   (backend/app/event_window.py). The list shows who would get what if it ran now. */
const WSTATE = { off: ["Not scheduled", "off"], scheduled: ["Scheduled", "warn"], applying: ["Applying", "warn"], applied: ["Applied · evening pass at 23:45", "on"],
  final: ["Evening pass running", "warn"], done: ["Done", "on"] };
const fmt = (iso) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

function AfterEvent({ e }) {
  const { toast } = useHub();
  const [d, reload] = useLoad(`/admin/event/${e.code}/window`);
  const [f, setF] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { if (d && !f) setF({ day: d.window.day, time: d.window.time || "18:30" }); }, [d, f]);
  if (!d || !f) return <div className="panel"><Loading /></div>;
  const w = d.window, p = d.preview, c = p.counts;
  const st = WSTATE[w.state] || [w.state, "off"];
  const save = async (on) => {
    await api(`/admin/event/${e.code}/window`, { method: "PUT", body: { on, day: f.day, time: f.time, finisher_days: w.finisher_days } });
    toast(on ? `Scheduled for ${f.day} at ${f.time}` : "Switched off"); reload();
  };
  return (
    <div className="panel stack">
      <div className="row between" style={{ flexWrap: "wrap" }}>
        <div className="stack" style={{ gap: 4 }}>
          <span className="label">After the event · how long attendees keep OwnerDesk</span>
          <span className="small muted">Finished all six engines: {w.finisher_days} more days (until {fmt(p.finished_until)}). Everyone else: until midnight on the event day ({fmt(p.left_early_until)}). Paying members aren't touched; nobody's work is deleted.</span>
        </div>
        <Pill kind={st[1]}>{st[0]}</Pill>
      </div>
      <div className="row" style={{ flexWrap: "wrap" }}>
        <Field label="Event day"><input className="input" type="date" value={f.day} onChange={(x) => setF({ ...f, day: x.target.value })} /></Field>
        <Field label="Apply at (India time)"><input className="input" type="time" value={f.time} onChange={(x) => setF({ ...f, time: x.target.value })} /></Field>
        <Busy className="btn sm primary" onError={setErr} disabled={!f.day || !f.time} run={() => save(true)}>{w.on ? "Save" : "Schedule"}</Busy>
        {w.on && <Busy className="btn sm ghost" onError={setErr} run={() => save(false)}>Switch off</Busy>}
        <Busy className="btn sm ghost" onError={setErr} run={async () => {
          if (!window.confirm(`Apply now? ${c.finished} finished attendee(s) keep OwnerDesk for ${w.finisher_days} more days; ${c.left_early} other(s) keep it until midnight on ${f.day}.`)) return;
          const r = await api(`/admin/event/${e.code}/window/apply`, { method: "POST", body: { day: f.day } });
          toast(`Applied: ${r.counts.finished} finished, ${r.counts.left_early} until midnight`); reload();
        }}>Apply now</Busy>
      </div>
      <FormError msg={err} />
      <span className="small muted">
        If it ran now: <b>{c.finished}</b> finished · <b>{c.left_early}</b> until midnight · {c.paid} paying (not touched).
        {w.applied_at && <> Last applied {ago(w.applied_at)}{w.counts ? ` (${w.counts.finished} finished, ${w.counts.left_early} until midnight)` : ""}.</>}
        {" "}<button className="btn sm ghost" onClick={reload}>Refresh</button>
      </span>
      {p.rows.length > 0 && (
        <div style={{ overflowX: "auto", maxHeight: 420 }}>
          <table className="t cards">
            <thead><tr><th>Attendee</th>{Object.entries(d.engines).map(([k, l]) => <th key={k}>{l}</th>)}<th>Keeps OwnerDesk until</th></tr></thead>
            <tbody>
              {p.rows.map((r) => (
                <tr key={r.id}>
                  <td data-l="Attendee">{r.name || "No name"} <span className="small muted mono">··{r.phone_ends}</span></td>
                  {Object.keys(d.engines).map((k) => <td key={k} data-l={d.engines[k]}>{r.engines[k] ? "✓" : "—"}</td>)}
                  <td data-l="Until">{r.finished ? <Pill kind="on">{fmt(r.until)}</Pill> : fmt(r.until)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Live({ code }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    let stop = false;
    let t;
    const tick = async () => {
      try { const r = await api(`/admin/event/${code}/live`); if (!stop) { setD(r); setErr(""); } } catch (e) { if (!stop) setErr(e.message); }
      if (!stop) t = setTimeout(tick, 5000);
    };
    tick();
    return () => { stop = true; clearTimeout(t); };
  }, [code]);
  if (!d) return err ? <FormError msg={err} /> : <Loading />;
  const r = d.runs;
  return (
    <div className="stack ev-admin">
      <div className="ev-nums">
        <div className="ev-num"><span className="label">Packs started</span><b>{r.started}</b><span className="small muted">{r.waiting} waiting · {r.writing} being written</span></div>
        <div className="ev-num"><span className="label">Packs ready</span><b>{r.ready}</b><span className="small muted">{r.failed ? `${r.failed} failed` : "none failed"}</span></div>
        <div className="ev-num"><span className="label">Saved to a hub</span><b>{r.saved}</b><span className="small muted">{d.accounts} accounts in this cohort</span></div>
        <div className="ev-num"><span className="label">Paid members</span><b className="money">{d.members_paid}</b><span className="small muted">AI so far ₹{d.ai_cost_inr}</span></div>
      </div>
      <p className="small muted">
        First things in {d.seconds.first_things ?? "—"} s (middle pack) · everything in {d.seconds.everything_median ?? "—"} s, slowest {d.seconds.everything_slowest ?? "—"} s.
        {" "}Measured on this event's packs. Refreshes every 5 seconds.
      </p>
      <div className="ev-areas">
        {AREAS.map(([k, label]) => (
          <div key={k} className="ev-area"><span className="label">{label}</span>
            <ul>{Object.entries(d.demos[k] || {}).map(([name, n]) => <li key={name}><span>{name}</span><b>{n}</b></li>)}</ul>
          </div>
        ))}
      </div>
    </div>
  );
}

function Runs({ code }) {
  const { toast } = useHub();
  const [filter, setFilter] = useState("");
  const [rows, reload] = useLoad(`/admin/event/${code}/runs?status=${filter}`, [filter]);
  return (
    <div className="stack">
      <div className="row">
        {[["", "All"], ["failed", "Failed"], ["ai_queued", "Waiting for AI"], ["done", "Ready"]].map(([v, l]) => (
          <button key={v} className={`btn sm ${filter === v ? "primary" : "ghost"}`} onClick={() => setFilter(v)}>{l}</button>
        ))}
        <button className="btn sm ghost" onClick={reload}>Refresh</button>
      </div>
      {!rows ? <Loading /> : !rows.length ? <Empty>No packs yet.</Empty> : (
        <table className="t cards">
          <thead><tr><th>Business</th><th>Status</th><th>AI</th><th>Saved</th><th>Seconds</th><th>Started</th><th /></tr></thead>
          <tbody>{rows.slice(0, 200).map((x) => (
            <tr key={x.id}>
              <td><b>{x.business || "—"}</b><div className="small muted">{x.website || "no website"}</div>{x.error && <div className="small" style={{ color: "var(--amber)" }}>{x.error}</div>}</td>
              <td data-l="Status"><Pill kind={STATUS[x.status]?.[1]}>{STATUS[x.status]?.[0] || x.status}</Pill></td>
              <td data-l="AI">{x.ai ? `₹${x.ai_cost_inr}` : "No"}</td>
              <td data-l="Saved">{x.saved ? "Yes" : "—"}</td>
              <td data-l="Seconds">{x.seconds ?? "—"}</td>
              <td data-l="Started" className="small muted">{ago(x.created_at)}</td>
              <td>{x.status === "failed" && <Busy className="btn sm" run={async () => { await api(`/admin/event/runs/${x.id}/retry`, { method: "POST" }); toast("Back in the queue"); reload(); }}>Try again</Busy>}</td>
            </tr>))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export default function AdminEvent() {
  const [list, reload] = useLoad("/admin/event");
  const [open, setOpen] = useState(null);
  const [tab, setTab] = useState("live");
  const [qr, setQr] = useState(null);
  const e = (list || []).find((x) => x.code === open) || (list || [])[0];
  return (
    <Sheet kicker="Admin · Live event" id="A-08" pillar="Admin" title={<>The room, <em>live</em>.</>}
      sub="Open the event link, put its QR on the projector, and watch packs being built and each demo being done.">
      <Preset />
      <Extras />
      <SharedReply />
      {!list ? <Loading /> : !list.length ? <Empty>Create a cohort first in <Link to="/admin">Admin</Link> (code, name, date). Each cohort can be an event.</Empty> : (
        <>
          <div className="row">
            {list.map((x) => (
              <button key={x.code} className={`btn sm ${e?.code === x.code ? "primary" : "ghost"}`} onClick={() => setOpen(x.code)}>
                {x.code}{x.open ? " · open" : ""}
              </button>
            ))}
          </div>
          {e && (
            <div className="panel">
              <div className="row between">
                <div className="stack" style={{ gap: 4 }}><b>{e.name || e.code}</b><span className="small mono">{e.link}</span></div>
                <div className="row"><Copy text={e.link} label="Copy link" /><button className="btn sm" onClick={() => setQr(e)}>Show the QR</button></div>
              </div>
              <WrongAddress link={e.link} />
              <Settings key={e.code + String(e.open) + e.pack_cap + e.ai_cap + (e.trial_until || "") + e.tokens + e.images + e.join_code} e={e} reload={reload} />
            </div>
          )}
          {e && <ThreeDay key={e.code + (e.threeday_until || "")} e={e} reload={reload} />}
          {e && <EventDay e={e} reload={reload} />}
          {e && <AfterEvent key={e.code} e={e} />}
          {e && (
            <>
              <div className="tabs">{[["live", "Live numbers"], ["runs", "Packs"]].map(([k, l]) => <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>)}</div>
              {tab === "live" ? <Live code={e.code} /> : <Runs code={e.code} />}
            </>
          )}
        </>
      )}
      {qr && (
        <Modal onClose={() => setQr(null)}>
          <div className="ev-qr">
            <span className="kicker">Scan to build your pack</span>
            <img src={`/api/admin/event/${qr.code}/qr.png`} alt={`QR code for ${qr.link}`} />
            <span className="mono">{qr.link.replace(/^https?:\/\//, "")}</span>
            <button className="btn ghost" onClick={() => setQr(null)}>Close</button>
          </div>
        </Modal>
      )}
    </Sheet>
  );
}
