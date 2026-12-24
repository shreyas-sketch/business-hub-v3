import React, { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ago, localPhone } from "../api.js";
import { Busy, Copy, Field, FormError, Sheet, useHub, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill } from "../v2.jsx";
import { EventBoard } from "./EventBoard.jsx";
import { FeatureStates, IndustryPicker } from "../templates.jsx";

const openHub = async (id, to = "/home") => { await api(`/view/${id}`, { method: "POST" }); window.location.href = to; };

/** v2.5: a coach's clients (admins see every owner). */
export function CoachClients() {
  const { me } = useHub();
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [paid, setPaid] = useState("");
  const [cohort, setCohort] = useState("");
  const [eventDone, setEventDone] = useState("");
  const params = new URLSearchParams({ ...(search && { q: search }), ...(paid && { paid }), ...(cohort && { cohort }) }).toString();
  const [d, reload] = useLoad(`/coach/clients${params ? `?${params}` : ""}`);
  const admin = me.user.level === "admin" || me.user.level === "superadmin";
  const all = d?.clients || [];
  // the one-day event: who did every hands-on activity (for the X-Ray after the event), worked out on the loaded list
  const list = eventDone === "all" ? all.filter((c) => c.event && c.event.done === c.event.total)
    : eventDone === "engines" ? all.filter((c) => c.event?.finished)
    : eventDone === "not" ? all.filter((c) => c.event && c.event.done < c.event.total) : all;
  const [others, setOthers] = useState(null);
  const { toast } = useHub();
  const findOthers = React.useCallback(async (q) => {
    if (admin || q.length < 2) { setOthers(null); return; }
    try { setOthers((await api(`/coach/find?q=${encodeURIComponent(q)}`)).owners.filter((o) => !o.mine)); } catch (e) { setOthers([]); }
  }, [admin]);
  React.useEffect(() => { findOthers(search); }, [search, findOthers]);
  return (
    <Sheet kicker={admin ? "OwnerDesk team · Owners' hubs" : "Coach · My clients"} id="C-01"
      title={admin ? <>Every owner's <em>hub</em>.</> : list.length ? <>{list.length} {list.length === 1 ? "client" : "clients"} in your <em>care</em>.</> : <>Your <em>clients</em>.</>}
      sub="Open a client to see their progress, set their industry, load their industry templates and leave notes. Search to find any other business owner and add them to your list. “Open their hub” shows their OwnerDesk exactly as they see it. Only you and the OwnerDesk team see templates; owners never do.">
      <EventBoard cohort={cohort} admin={admin} />
      <form className="tp-search" onSubmit={(e) => { e.preventDefault(); setSearch(q.trim()); }}>
        <input className="input" value={q} maxLength={60} placeholder="Search by business, name or phone" onChange={(e) => setQ(e.target.value)} aria-label="Search clients" />
        <button className="btn" type="submit">Search</button>
        {search && <button className="btn ghost" type="button" onClick={() => { setQ(""); setSearch(""); }}>Clear</button>}
      </form>
      <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <select className="select" style={{ width: "auto" }} value={paid} onChange={(e) => setPaid(e.target.value)} aria-label="Paid or not">
          <option value="">Paid and not paid</option>
          <option value="no">Didn't pay for Membership</option>
          <option value="yes">Paying members</option>
        </select>
        {(d?.cohorts || []).length > 0 && (
          <select className="select" style={{ width: "auto" }} value={cohort} onChange={(e) => setCohort(e.target.value)} aria-label="Event batch">
            <option value="">Every event batch</option>
            {d.cohorts.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        )}
        <select className="select" style={{ width: "auto" }} value={eventDone} onChange={(e) => setEventDone(e.target.value)} aria-label="Event activities">
          <option value="">Any event activities</option>
          <option value="all">Did every event activity</option>
          <option value="engines">Finished all six engines</option>
          <option value="not">Missed an event activity</option>
        </select>
        {list.length > 0 && (
          <a className="btn sm primary" href={`/api/coach/xrays.zip${params || eventDone ? `?${[params, eventDone && `event=${eventDone}`].filter(Boolean).join("&")}` : ""}`} download
            title="An X-Ray PDF for each client in this list (at most 100). New ones are written by AI, so a big batch takes a minute or two.">
            Download X-Rays for this list ({Math.min(list.length, 100)})
          </a>
        )}
      </div>
      {!d ? <Loading /> : !list.length ? (
        <Empty>{search || paid || cohort || eventDone ? "No client matches this list." : admin ? "No business owners yet." : "No clients are assigned to you yet. The OwnerDesk team assigns clients one by one or a whole event batch."}</Empty>
      ) : (
        <table className="t cards">
          <thead><tr><th>Business</th><th>Membership</th><th>Industry</th><th>Templates</th><th>Event</th><th>Setup</th><th>Last seen</th><th /></tr></thead>
          <tbody>{list.map((c) => (
            <tr key={c.id}>
              <td><Link to={`/coach/clients/${c.id}`}><b>{c.business || c.name || localPhone(c.phone)}</b></Link>
                <div className="small muted">{c.name}{c.city ? ` · ${c.city}` : ""} · {c.plan}{c.cohort ? ` · ${c.cohort}` : ""}</div></td>
              <td data-l="Membership">{c.paid ? <Pill kind="on">Paid</Pill> : <Pill kind="warn">Didn't pay</Pill>}</td>
              <td data-l="Industry" className="small">{c.industry || <span className="muted">Not picked</span>}</td>
              <td data-l="Templates">{!c.industry ? <Pill kind="warn">Pick the industry</Pill> : <Pill kind="on">{c.templates_used} used</Pill>}</td>
              <td data-l="Event" className="small">{c.event ? <Pill kind={c.event.done === c.event.total ? "on" : c.event.done ? "warn" : "off"}>{c.event.done} of {c.event.total}</Pill> : null}
                {c.event?.finished && <div className="muted">All six engines</div>}</td>
              <td data-l="Setup" className="small">{c.signup_form ? <Pill kind="on">Sign-up form filled</Pill> : <Pill kind="warn">No sign-up form</Pill>}
                {c.blueprint && <> {c.blueprint === "draft" ? <Pill kind="warn">Blueprint: draft</Pill> : <Pill kind="on">Blueprint {c.blueprint}</Pill>}</>}
                {c.blueprint_standard && <span className="muted"> · standard text used</span>}
                <div>Knowledge Hub {c.knowledge_percent}% · website {c.website === "live" ? "live" : c.website === "draft" ? "draft" : "not made"}</div></td>
              <td data-l="Last seen" className="small muted">{c.last_seen ? ago(c.last_seen) : "Never"}</td>
              <td><Link className="btn sm" to={`/coach/clients/${c.id}`}>Open</Link></td>
            </tr>
          ))}</tbody>
        </table>
      )}
      {!admin && !search && <p className="small muted">Looking for an owner who isn't in your list? Search by business, name or phone and add them.</p>}
      {!admin && search && others && (
        <div className="stack">
          <span className="label">Other business owners matching “{search}”</span>
          {!others.length ? <Empty>No other owner matches. Try the business name or the last digits of their phone.</Empty> : (
            <table className="t cards">
              <thead><tr><th>Business</th><th>Phone</th><th>Coach now</th><th /></tr></thead>
              <tbody>{others.map((o) => (
                <tr key={o.id}>
                  <td><b>{o.business || o.name || "—"}</b><div className="small muted">{o.name}{o.city ? ` · ${o.city}` : ""}{o.cohort ? ` · ${o.cohort}` : ""}</div></td>
                  <td data-l="Phone" className="small">{o.phone}</td>
                  <td data-l="Coach now" className="small">{o.coaches.length ? o.coaches.join(", ") : <span className="muted">None</span>}
                    {o.signup_form && <div className="muted">Sign-up form filled</div>}</td>
                  <td><Busy className="btn sm primary" run={async () => {
                    await api(`/coach/clients/${o.id}/add`, { method: "POST" });
                    toast(`${o.business || o.name} added to your clients`); reload(); findOthers(search);
                  }}>Add to my clients</Busy></td>
                </tr>
              ))}</tbody>
            </table>
          )}
        </div>
      )}
    </Sheet>
  );
}

function Suggest({ industry, features }) {
  const { toast } = useHub();
  const [f, setF] = useState({ feature: features[0]?.feature || "", text: "" });
  const [err, setErr] = useState("");
  return (
    <div className="panel">
      <span className="label">Suggest a change to a template</span>
      <p className="small muted">For every owner in this industry. A super admin reads it and makes the change.</p>
      <Field label="Which template">
        <select className="select" value={f.feature} onChange={(e) => setF({ ...f, feature: e.target.value })}>
          {features.map((x) => <option key={x.feature} value={x.feature}>{x.label}</option>)}
        </select>
      </Field>
      <textarea className="textarea" maxLength={2000} value={f.text} placeholder="What should change, and why" aria-label="Your suggestion" onChange={(e) => setF({ ...f, text: e.target.value })} />
      <FormError msg={err} />
      <Busy className="btn sm" disabled={f.text.trim().length < 5} onError={(e) => setErr(e.message)}
        run={async () => { await api("/coach/suggestions", { method: "POST", body: { industry, feature: f.feature, text: f.text.trim() } }); setF({ ...f, text: "" }); toast("Sent to the super admin"); }}>Send</Busy>
    </div>
  );
}

/** The client's answers to the 13 sign-up questions. The main download is the Business Blueprint made from them;
 *  the plain list of answers is a second, smaller link. */
function SignupAnswers({ id }) {
  const [s, setS] = useState(null);
  const [open, setOpen] = useState(false);
  React.useEffect(() => { api(`/coach/clients/${id}/signup-form`).then(setS).catch(() => setS({ done: false, rows: [] })); }, [id]);
  if (!s) return null;
  return (
    <div className="panel">
      <div className="row between">
        <span className="label">Sign-up form</span>
        {s.done && <a className="btn sm primary" href={`/api/coach/clients/${id}/blueprint.pdf`} download>Download the Business Blueprint (PDF)</a>}
      </div>
      {!s.done ? <p className="small muted">They haven't filled in the 15-question sign-up form yet. New owners are asked as soon as they sign up.</p> : (
        <>
          <p className="small">Filled in {new Date(s.at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}. Use it to prepare their blueprint before the event.</p>
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <button className="btn sm ghost" onClick={() => setOpen(!open)}>{open ? "Hide the answers" : "Show the answers"}</button>
            <a className="btn sm ghost" href={`/api/coach/clients/${id}/signup-form.pdf`} download>Just the answers (PDF)</a>
          </div>
          {open && (
            <table className="t cards">
              <tbody>{s.rows.map((r) => (
                <tr key={r.question}><td className="small muted">{r.question}</td><td data-l="Answer"><b>{r.answer}</b></td></tr>
              ))}</tbody>
            </table>
          )}
        </>
      )}
    </div>
  );
}

const BP_STATE = { draft: <Pill kind="warn">Draft</Pill>, approved: <Pill kind="on">Approved</Pill>, sent: <Pill kind="on">Sent</Pill> };

/** The Business Blueprint: the 9-page plan Claude writes from the 13 sign-up answers. The coach checks the written parts,
 *  approves, downloads and sends it, then walks the owner through it on a call. Library items, statuses and the order are locked. */
function Blueprint({ id, hasForm }) {
  const { toast } = useHub();
  const [b, setB] = useState(null);
  const [err, setErr] = useState("");
  const [draft, setDraft] = useState({});
  const [coach, setCoach] = useState({ name: "", phone: "" });
  const [preview, setPreview] = useState(0);
  const [open, setOpen] = useState(false);
  const take = (v) => { setB(v); setDraft({}); setCoach(v.coach); };
  const load = async () => { setErr(""); try { take(await api(`/coach/clients/${id}/blueprint`)); setOpen(true); } catch (e) { setErr(e.message); } };
  if (!hasForm) return (
    <div className="panel">
      <span className="label">Business Blueprint</span>
      <p className="small muted">The blueprint is written from the owner's sign-up answers. They haven't filled them in yet; it's made as soon as they do.</p>
    </div>
  );
  const changed = Object.keys(draft).length > 0 || (b && (coach.name !== b.coach.name || coach.phone !== b.coach.phone));
  const save = async () => {
    const v = await api(`/coach/clients/${id}/blueprint`, { method: "PUT", body: { edits: draft, coach_name: coach.name, coach_phone: coach.phone } });
    take(v); setPreview((n) => (n ? n + 1 : 0)); toast("Blueprint saved");
  };
  const engines = b ? b.document.engines.map((e) => e.key) : [];
  const order = (f) => {
    const p = f.path.split(".");
    if (p[0] === "engines") return 300 + engines.indexOf(p[1]);
    return { cover: 100, summary: 200, findings: 250, slots: 400, growth_how: 500 }[p[0]] + (p[0] === "findings" ? Number(p[1]) : 0);
  };
  const waText = b ? `Hello ${b.document.owner_name}, here is the Business Blueprint I prepared for ${b.document.business_name || "your business"}. I'll call you to walk you through it. — ${coach.name || b.document.coach_name}` : "";
  const wa = b?.whatsapp ? `https://wa.me/${b.whatsapp.replace(/\D/g, "")}?text=${encodeURIComponent(waText)}` : "";
  return (
    <div className="panel">
      <div className="row between">
        <span className="label">Business Blueprint · before the event</span>
        <a className="btn sm primary" href={`/api/coach/clients/${id}/blueprint.pdf`} download>Download the Business Blueprint (PDF)</a>
      </div>
      <p className="small muted">A 9-page plan for their business, written by Claude from their sign-up answers. Check the written parts, approve it, send it, then walk them through it on a call.</p>
      {!b ? <Busy className="btn sm" run={load}>Open the blueprint</Busy> : (
        <>
          <div className="row" style={{ gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            {BP_STATE[b.state]}
            <span className="small muted">
              {b.source === "ai" ? "Written by Claude" : "Standard text (Claude isn't connected)"} {ago(b.generated_at)} · version {b.version}
              {b.source === "ai" && b.fallback_fields.length > 0 ? ` · standard text used in ${b.fallback_fields.length} place${b.fallback_fields.length > 1 ? "s" : ""}` : ""}
            </span>
            <button className="btn sm ghost" onClick={() => setOpen(!open)}>{open ? "Hide" : "Show"}</button>
          </div>
          {b.overflow && <p className="small" role="alert"><b>Some text runs past a page</b> ({b.pages} pages instead of 9). Shorten the longest written parts.</p>}
          {open && (
            <div className="stack" style={{ marginTop: 8 }}>
              <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                {b.state === "draft" && <Busy className="btn sm primary" disabled={changed} run={async () => { take(await api(`/coach/clients/${id}/blueprint/approve`, { method: "POST" })); toast("Blueprint approved"); }}>Approve</Busy>}
                {b.state === "approved" && wa && <a className="btn sm" href={wa} target="_blank" rel="noreferrer">Send on WhatsApp</a>}
                {b.state === "approved" && wa && <Copy text={waText} label="Copy message" className="btn sm ghost" />}
                {b.state === "approved" && <Busy className="btn sm primary" run={async () => { take(await api(`/coach/clients/${id}/blueprint/sent`, { method: "POST" })); toast("Marked as sent"); }}>Mark as sent</Busy>}
                <button className="btn sm ghost" onClick={() => setPreview(preview ? 0 : 1)}>{preview ? "Hide the preview" : "Preview the PDF"}</button>
                <Busy className="btn sm ghost" run={async () => {
                  const edited = b.fields.some((f) => f.edited);
                  const discard = edited && window.confirm("Write it again and throw away your edits too?\n\nOK: throw them away. Cancel: keep your edits.");
                  take(await api(`/coach/clients/${id}/blueprint/regenerate`, { method: "POST", body: { discard_edits: discard } })); toast("Blueprint written again");
                }}>Write it again</Busy>
              </div>
              {b.state === "approved" && <p className="small muted">Download the PDF, attach it in the WhatsApp chat (or email it), then press Mark as sent.</p>}
              {preview > 0 && <a className="small" href={`/api/coach/clients/${id}/blueprint.pdf?inline=1`} target="_blank" rel="noreferrer">Open the PDF in a new tab</a>}
              {preview > 0 && <iframe title="Blueprint preview" key={preview} src={`/api/coach/clients/${id}/blueprint.pdf?inline=1&v=${preview}`} style={{ width: "100%", height: 720, border: "1px solid var(--line, #ddd)" }} />}
              <div className="grid2" style={{ alignItems: "start" }}>
                <div className="stack">
                  <span className="label">The written parts</span>
                  <p className="small muted">Edit any of these. The Immediate and Next items, the statuses and the order are fixed: if an answer is wrong, correct it with the owner and press Write it again.</p>
                  <div className="grid2">
                    <Field label="Your name on the blueprint"><input className="input" maxLength={80} value={coach.name} onChange={(e) => setCoach({ ...coach, name: e.target.value })} /></Field>
                    <Field label="Your phone"><input className="input" maxLength={24} value={coach.phone} onChange={(e) => setCoach({ ...coach, phone: e.target.value })} /></Field>
                  </div>
                  {[...b.fields].sort((x, y) => order(x) - order(y)).map((f) => {
                    const value = draft[f.path] ?? f.text;
                    return (
                      <Field key={f.path} label={<>{f.label}{f.standard && <span className="small muted"> · standard text used</span>}{f.edited && <span className="small muted"> · edited</span>}</>}>
                        <textarea className="textarea" rows={f.max > 300 ? 4 : f.max > 120 ? 2 : 1} maxLength={f.max} value={value} aria-label={f.label}
                          onChange={(e) => setDraft({ ...draft, [f.path]: e.target.value })} />
                        {f.edited && <button className="btn sm ghost" style={{ alignSelf: "flex-start" }} onClick={(e) => { e.preventDefault(); setDraft({ ...draft, [f.path]: "" }); }}>Use the written text</button>}
                      </Field>
                    );
                  })}
                  <Busy className="btn primary" disabled={!changed} run={save}>Save changes</Busy>
                  {b.state !== "draft" && changed && <p className="small muted">Saving a change puts it back to draft, to approve again.</p>}
                </div>
                <div className="stack">
                  <span className="label">For your call (not in the PDF)</span>
                  <p className="small"><b>Open with their two priorities</b></p>
                  {b.panel.open_with.map((e) => (
                    <div key={e.engine} className="tp-row" style={{ display: "block" }}>
                      <p className="small" style={{ margin: 0 }}><b>{e.engine}</b> · {e.status}</p>
                      {e.answers.map((a) => <p key={a.q} className="small muted" style={{ margin: 0 }}>{a.q} “{a.a}”</p>)}
                    </div>
                  ))}
                  <p className="small"><b>{b.panel.build_heading}</b></p>
                  <ol className="small">{b.panel.build.map((x) => x.items.map((t, i) => <li key={`${x.engine}-${i}`}><b>{x.engine}:</b> {t}</li>))}</ol>
                  <p className="small"><b>Say:</b> “{b.panel.talk_track}”</p>
                  <p className="small muted">{b.panel.reminder}</p>
                  <span className="label">Their six engines, in order</span>
                  <table className="t cards"><tbody>{b.document.engines.map((e) => (
                    <tr key={e.key}><td><b>{e.n}. {e.name}</b></td><td data-l="Status" className="small">{e.status_label}</td><td data-l="They said" className="small muted">{e.answer}</td></tr>
                  ))}</tbody></table>
                </div>
              </div>
            </div>
          )}
        </>
      )}
      <FormError msg={err} />
    </div>
  );
}

const XRAY_MODE = {
  paid: { pill: <Pill kind="on">Paid</Pill>, miss: "Membership features to use next" },
  losing: { pill: <Pill kind="warn">Didn't pay</Pill>, miss: "What they'd lose without Membership" },
  keeps: { pill: <Pill kind="warn">Didn't pay · keeps the full hub</Pill>, miss: "Features they have and haven't used yet" },
};

/** The X-Ray: the AI's brief for the coach's call after the event, and its PDF. */
function XRay({ id }) {
  const { toast } = useHub();
  const [x, setX] = useState(null);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState(false);
  const load = async () => { setErr(""); try { setX(await api(`/coach/clients/${id}/xray`)); setOpen(true); } catch (e) { setErr(e.message); } };
  const b = x?.brief;
  return (
    <div className="panel">
      <div className="row between">
        <span className="label">X-Ray · the brief for your call</span>
        <a className="btn sm primary" href={`/api/coach/clients/${id}/xray.pdf`} download>Download the X-Ray (PDF)</a>
      </div>
      <p className="small muted">After the event: what they answered, built and did, where they're stuck, what they'd lose without Membership (or, when nothing switches off for them, what to use next), and what to say on the call. Written by AI from their facts; kept for a day.</p>
      {!x ? <Busy className="btn sm" run={load}>Show the X-Ray here</Busy> : (
        <>
          <div className="row" style={{ gap: 8, alignItems: "center" }}>
            {(XRAY_MODE[x.mode] || XRAY_MODE.losing).pill}
            <span className="small muted">{x.access} · made {ago(x.at)}{x.by ? ` for ${x.by}` : ""}{x.source === "rules" ? " · written by rules (the AI wasn't available)" : ""}</span>
            <button className="btn sm ghost" onClick={() => setOpen(!open)}>{open ? "Hide" : "Show"}</button>
            <Busy className="btn sm ghost" run={async () => { setX(await api(`/coach/clients/${id}/xray`, { method: "POST" })); setOpen(true); toast("New X-Ray written"); }}>Write it again</Busy>
          </div>
          {open && b && (
            <div className="stack" style={{ marginTop: 8 }}>
              <p><b>{b.headline}</b></p>
              <div className="grid2" style={{ alignItems: "start" }}>
                <div><span className="label">Where they're stuck</span><ul className="tp-list small">{b.stuck.map((t, i) => <li key={i}>{t}</li>)}</ul></div>
                <div><span className="label">What they built and did</span><ul className="tp-list small">{b.built.map((t, i) => <li key={i}>{t}</li>)}</ul></div>
              </div>
              {b.miss.length > 0 && (<>
                <span className="label">{(XRAY_MODE[x.mode] || XRAY_MODE.losing).miss}</span>
                <table className="t cards"><tbody>{b.miss.map((m, i) => <tr key={i}><td><b>{m.feature}</b></td><td data-l="Why" className="small">{m.why}</td></tr>)}</tbody></table>
              </>)}
              <span className="label">On the call</span>
              <ol className="small">{b.talking_points.map((t, i) => <li key={i}>{t}</li>)}</ol>
              <p className="small"><b>Ask:</b> {b.question}</p>
            </div>
          )}
        </>
      )}
      <FormError msg={err} />
    </div>
  );
}

/** The one-day event's hands-on activities (numbered as on the event checklist): done or not, and what they built.
    Coaches write the X-Ray for attendees who did every one. */
function EventChecklist({ e }) {
  return (
    <div className="panel">
      <div className="row between" style={{ flexWrap: "wrap" }}>
        <span className="label">Event activities{e.cohort ? ` · batch ${e.cohort}` : ""}</span>
        <span className="row" style={{ gap: 6 }}>
          <Pill kind={e.done === e.total ? "on" : e.done ? "warn" : "off"}>{e.done} of {e.total} done</Pill>
          {e.finished ? <Pill kind="on">All six engines</Pill> : <Pill kind="off">Not all six engines</Pill>}
        </span>
      </div>
      <table className="t cards">
        <tbody>{e.items.map((x) => (
          <tr key={x.n}>
            <td style={{ width: 36 }} className="mono small muted">{x.n}</td>
            <td><b>{x.label}</b>{x.built && <div className="small muted" style={{ wordBreak: "break-word" }}>{x.built}</div>}</td>
            <td data-l="Done" style={{ width: 90 }}>{x.done ? <Pill kind="on">Done</Pill> : <Pill kind="warn">Not yet</Pill>}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

/** What the client did in OwnerDesk, newest first. */
function Activity({ id }) {
  const [a, setA] = useState(null);
  const [all, setAll] = useState(false);
  React.useEffect(() => { api(`/coach/clients/${id}/activity`).then((r) => setA(r.activity)).catch(() => setA([])); }, [id]);
  if (!a) return null;
  const shown = all ? a : a.slice(0, 12);
  return (
    <div className="panel">
      <span className="label">Their activity in OwnerDesk</span>
      {!a.length ? <Empty>Nothing recorded yet.</Empty> : (
        <>
          {shown.map((x, i) => <div key={i} className="tp-row"><p className="small" style={{ margin: 0 }}>{x.what}</p><span className="small muted">{x.when}</span></div>)}
          {a.length > 12 && <button className="btn sm ghost" onClick={() => setAll(!all)}>{all ? "Show less" : `Show all ${a.length}`}</button>}
        </>
      )}
    </div>
  );
}

/** One client: progress, industry and go-ahead, load the templates, notes, and what changed. */
export function CoachClient() {
  const { id } = useParams();
  const { toast } = useHub();
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [results, setResults] = useState(null);
  const [note, setNote] = useState("");
  const [replace, setReplace] = useState(false);
  React.useEffect(() => { api(`/coach/clients/${id}`).then(setD).catch((e) => setErr(e.message)); }, [id]);
  if (err && !d) return <Sheet kicker="Coach · Client" id="C-02" title={<>Client not <em>found</em>.</>} sub={err}><Link className="btn" to="/coach">Back to my clients</Link></Sheet>;
  if (!d) return <Sheet kicker="Coach · Client" id="C-02" title="Loading…"><Loading /></Sheet>;
  const c = d.client;
  const t = d.templates;
  return (
    <Sheet kicker="Coach · Client" id="C-02" title={<>{c.business || c.name || "This client"}<em>.</em></>}
      sub={`${c.name}${c.city ? ` · ${c.city}` : ""} · ${c.paid ? "paid" : "didn't pay"} · ${c.plan}${c.cohort ? ` · batch ${c.cohort}` : ""} · last seen ${c.last_seen ? ago(c.last_seen) : "never"}`}
      actions={<><Link className="btn ghost" to="/coach">All clients</Link>
        {d.level === "coach" && <Busy className="btn ghost" run={async () => {
          if (!window.confirm("Take this owner off your client list?")) return;
          const r = await api(`/coach/clients/${c.id}/add`, { method: "DELETE" });
          if (r.still_yours) toast("They're still yours through their event batch, which the OwnerDesk team assigned."); else window.location.href = "/coach";
        }}>Remove from my clients</Busy>}
        <Busy className="btn primary" run={() => openHub(c.id)}>Open their hub</Busy></>}>
      <div className="panel">
        <span className="label">Progress in OwnerDesk</span>
        <div className="tp-stats">{d.progress.map((p) => <div key={p.label}><span className="small muted">{p.label}</span><b>{p.value}</b></div>)}</div>
        <p className="small muted">Open their hub to see the details: customers, chats, invoices, money owed and everything else.</p>
      </div>

      {d.event && <EventChecklist e={d.event} />}

      <Blueprint id={c.id} hasForm={c.signup_form} />

      <XRay id={c.id} />

      <div className="grid2" style={{ alignItems: "start" }}>
        <SignupAnswers id={c.id} />
        <Activity id={c.id} />
      </div>

      <div className="grid2" style={{ alignItems: "start" }}>
        <div className="panel">
          <span className="label">Load an industry's templates</span>
          {c.what_you_do && <p className="small">What they wrote: “{c.what_you_do}”</p>}
          {t.pick.industry && <p className="small">Now loaded: <b>{t.industries.find((i) => i.key === t.pick.industry)?.label || t.pick.industry}</b> · {t.available} ready, {t.used} used.</p>}
          <IndustryPicker data={t} saveLabel="Load these templates for them"
            changeNote="Switching industry replaces everything: the old industry's templates are taken out (anything edited by hand stays), the new industry's are loaded, and every SOP nobody has edited is rewritten for the new industry."
            onSave={async (body) => {
              const r = await api(`/coach/clients/${c.id}/load`, { method: "POST", body: { ...body, replace } });
              setResults(r.results); setD(r); setReplace(false); toast("Templates loaded");
            }}>
            {t.used > 0 && (
              <label className="row small" style={{ gap: 8 }}>
                <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
                Same industry: redo all {t.used} templates already used (take them out first)
              </label>
            )}
          </IndustryPicker>
          <p className="small muted">Templates go in complete: blanks are filled from their Knowledge Hub, and where it has nothing, with a typical value that's listed as “to check”. Loading fills only what's empty in their hub. Taking a template out keeps anything changed since. Win-Back and the compliance calendar need choices only the owner can make: open their hub and use those two with them. The owner never sees the templates, only what they fill in.</p>
        </div>
        <div className="panel">
          <span className="label">What loading did</span>
          {!results ? <p className="small muted">Pick the industry and press Load. What was filled, taken out or skipped shows here.</p> : (
            <ul className="tp-list small">{results.map((r, i) => <li key={`${r.feature}-${i}`}><b>{r.label}</b>: {r.done ? r.note : <span className="muted">{r.note || "Not done"}</span>}</li>)}</ul>
          )}
        </div>
      </div>

      {t.pick.industry && <><span className="label">Their templates</span><FeatureStates features={t.features} linkPages={false} /></>}

      <div className="grid2" style={{ alignItems: "start" }}>
        <div className="panel">
          <span className="label">Notes for the owner</span>
          <p className="small muted">The owner sees these on their Your coach page.</p>
          <textarea className="textarea" maxLength={1000} value={note} aria-label="New note" placeholder="e.g. Fill in your prices in the Knowledge Hub before our next call." onChange={(e) => setNote(e.target.value)} />
          <Busy className="btn sm" disabled={note.trim().length < 2} run={async () => { setD(await api(`/coach/clients/${c.id}/notes`, { method: "POST", body: { text: note.trim() } })); setNote(""); toast("Note saved"); }}>Save the note</Busy>
          {t.notes.map((n, i) => <div key={i} className="tp-row"><p className="small" style={{ margin: 0, whiteSpace: "pre-wrap" }}>{n.text}</p><span className="small muted">{n.by} · {ago(n.at)}</span></div>)}
        </div>
        <div className="panel">
          <span className="label">What coaches and the team changed</span>
          {!t.changes.length ? <Empty>No changes yet.</Empty> : t.changes.map((x, i) => (
            <div key={i} className="tp-row"><p className="small" style={{ margin: 0 }}>{x.what}</p><span className="small muted">{x.by} · {ago(x.at)}</span></div>
          ))}
        </div>
      </div>
      {t.pick.industry && <Suggest industry={t.pick.industry} features={t.features} />}
    </Sheet>
  );
}
