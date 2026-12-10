import React, { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ago, localPhone } from "../api.js";
import { Busy, Field, FormError, Sheet, useHub, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill } from "../v2.jsx";
import { FeatureStates, IndustryPicker } from "../templates.jsx";

const openHub = async (id, to = "/home") => { await api(`/view/${id}`, { method: "POST" }); window.location.href = to; };

/** v2.5: a coach's clients (admins see every owner). */
export function CoachClients() {
  const { me } = useHub();
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [paid, setPaid] = useState("");
  const [cohort, setCohort] = useState("");
  const params = new URLSearchParams({ ...(search && { q: search }), ...(paid && { paid }), ...(cohort && { cohort }) }).toString();
  const [d, reload] = useLoad(`/coach/clients${params ? `?${params}` : ""}`);
  const admin = me.user.level === "admin" || me.user.level === "superadmin";
  const list = d?.clients || [];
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
        {list.length > 0 && (
          <a className="btn sm primary" href={`/api/coach/xrays.zip${params ? `?${params}` : ""}`} download
            title="An X-Ray PDF for each client in this list (at most 100). New ones are written by AI, so a big batch takes a minute or two.">
            Download X-Rays for this list ({Math.min(list.length, 100)})
          </a>
        )}
      </div>
      {!d ? <Loading /> : !list.length ? (
        <Empty>{search || paid || cohort ? "No client matches this list." : admin ? "No business owners yet." : "No clients are assigned to you yet. The OwnerDesk team assigns clients one by one or a whole event batch."}</Empty>
      ) : (
        <table className="t cards">
          <thead><tr><th>Business</th><th>Membership</th><th>Industry</th><th>Templates</th><th>Setup</th><th>Last seen</th><th /></tr></thead>
          <tbody>{list.map((c) => (
            <tr key={c.id}>
              <td><Link to={`/coach/clients/${c.id}`}><b>{c.business || c.name || localPhone(c.phone)}</b></Link>
                <div className="small muted">{c.name}{c.city ? ` · ${c.city}` : ""} · {c.plan}{c.cohort ? ` · ${c.cohort}` : ""}</div></td>
              <td data-l="Membership">{c.paid ? <Pill kind="on">Paid</Pill> : <Pill kind="warn">Didn't pay</Pill>}</td>
              <td data-l="Industry" className="small">{c.industry || <span className="muted">Not picked</span>}</td>
              <td data-l="Templates">{!c.industry ? <Pill kind="warn">Pick the industry</Pill> : <Pill kind="on">{c.templates_used} used</Pill>}</td>
              <td data-l="Setup" className="small">{c.signup_form ? <Pill kind="on">Sign-up form filled</Pill> : <Pill kind="warn">No sign-up form</Pill>}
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

/** The client's answers to the 13 sign-up questions, and the PDF to download. */
function SignupAnswers({ id }) {
  const [s, setS] = useState(null);
  const [open, setOpen] = useState(false);
  React.useEffect(() => { api(`/coach/clients/${id}/signup-form`).then(setS).catch(() => setS({ done: false, rows: [] })); }, [id]);
  if (!s) return null;
  return (
    <div className="panel">
      <div className="row between">
        <span className="label">Sign-up form</span>
        {s.done && <a className="btn sm primary" href={`/api/coach/clients/${id}/signup-form.pdf`} download>Download the answers (PDF)</a>}
      </div>
      {!s.done ? <p className="small muted">They haven't filled in the 13-question sign-up form yet. New owners are asked as soon as they sign up.</p> : (
        <>
          <p className="small">Filled in {new Date(s.at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}. Use it to prepare their blueprint before the event.</p>
          <button className="btn sm ghost" onClick={() => setOpen(!open)}>{open ? "Hide the answers" : "Show the answers"}</button>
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
