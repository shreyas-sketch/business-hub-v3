import React, { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ago, day, localPhone } from "../api.js";
import { Busy, Field, FormError, Sheet, useHub, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill } from "../v2.jsx";
import { FeatureStates, IndustryPicker } from "../templates.jsx";

const openHub = async (id, to = "/home") => { await api(`/view/${id}`, { method: "POST" }); window.location.href = to; };

/** v2.5: a coach's clients (admins see every owner). */
export function CoachClients() {
  const { me } = useHub();
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [d] = useLoad(`/coach/clients${search ? `?q=${encodeURIComponent(search)}` : ""}`);
  const admin = me.user.level === "admin" || me.user.level === "superadmin";
  const list = d?.clients || [];
  return (
    <Sheet kicker={admin ? "OwnerDesk team · Owners' hubs" : "Coach · My clients"} id="C-01"
      title={admin ? <>Every owner's <em>hub</em>.</> : list.length ? <>{list.length} {list.length === 1 ? "client" : "clients"} in your <em>care</em>.</> : <>Your <em>clients</em>.</>}
      sub="Open a client to see their progress, set their industry, give the go-ahead for their templates and leave notes. “Open their hub” shows their OwnerDesk exactly as they see it.">
      <form className="tp-search" onSubmit={(e) => { e.preventDefault(); setSearch(q.trim()); }}>
        <input className="input" value={q} maxLength={60} placeholder="Search by business, name or phone" onChange={(e) => setQ(e.target.value)} aria-label="Search clients" />
        <button className="btn" type="submit">Search</button>
        {search && <button className="btn ghost" type="button" onClick={() => { setQ(""); setSearch(""); }}>Clear</button>}
      </form>
      {!d ? <Loading /> : !list.length ? (
        <Empty>{search ? "No client matches that search." : admin ? "No business owners yet." : "No clients are assigned to you yet. The OwnerDesk team assigns clients one by one or a whole event batch."}</Empty>
      ) : (
        <table className="t cards">
          <thead><tr><th>Business</th><th>Industry</th><th>Templates</th><th>Setup</th><th>Last seen</th><th /></tr></thead>
          <tbody>{list.map((c) => (
            <tr key={c.id}>
              <td><Link to={`/coach/clients/${c.id}`}><b>{c.business || c.name || localPhone(c.phone)}</b></Link>
                <div className="small muted">{c.name}{c.city ? ` · ${c.city}` : ""} · {c.plan}{c.cohort ? ` · ${c.cohort}` : ""}</div></td>
              <td data-l="Industry" className="small">{c.industry || <span className="muted">Not picked</span>}</td>
              <td data-l="Templates">{!c.industry ? <Pill kind="warn">Pick the industry</Pill> : c.unlocked ? <Pill kind="on">Open · {c.templates_used} used</Pill> : <Pill kind="warn">Waiting for go-ahead</Pill>}</td>
              <td data-l="Setup" className="small">Knowledge Hub {c.knowledge_percent}% · website {c.website === "live" ? "live" : c.website === "draft" ? "draft" : "not made"}</td>
              <td data-l="Last seen" className="small muted">{c.last_seen ? ago(c.last_seen) : "Never"}</td>
              <td><Link className="btn sm" to={`/coach/clients/${c.id}`}>Open</Link></td>
            </tr>
          ))}</tbody>
        </table>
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

/** One client: progress, industry and go-ahead, load the templates, notes, and what changed. */
export function CoachClient() {
  const { id } = useParams();
  const { toast } = useHub();
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [results, setResults] = useState(null);
  const [note, setNote] = useState("");
  React.useEffect(() => { api(`/coach/clients/${id}`).then(setD).catch((e) => setErr(e.message)); }, [id]);
  if (err && !d) return <Sheet kicker="Coach · Client" id="C-02" title={<>Client not <em>found</em>.</>} sub={err}><Link className="btn" to="/coach">Back to my clients</Link></Sheet>;
  if (!d) return <Sheet kicker="Coach · Client" id="C-02" title="Loading…"><Loading /></Sheet>;
  const c = d.client;
  const t = d.templates;
  return (
    <Sheet kicker="Coach · Client" id="C-02" title={<>{c.business || c.name || "This client"}<em>.</em></>}
      sub={`${c.name}${c.city ? ` · ${c.city}` : ""} · ${c.plan}${c.cohort ? ` · batch ${c.cohort}` : ""} · last seen ${c.last_seen ? ago(c.last_seen) : "never"}`}
      actions={<><Link className="btn ghost" to="/coach">All clients</Link><Busy className="btn primary" run={() => openHub(c.id)}>Open their hub</Busy></>}>
      <div className="panel">
        <span className="label">Progress in OwnerDesk</span>
        <div className="tp-stats">{d.progress.map((p) => <div key={p.label}><span className="small muted">{p.label}</span><b>{p.value}</b></div>)}</div>
        <p className="small muted">Open their hub to see the details: customers, chats, invoices, money owed and everything else.</p>
      </div>

      <div className="grid2" style={{ alignItems: "start" }}>
        <div className="panel">
          <span className="label">Industry</span>
          {c.what_you_do && <p className="small">What they wrote: “{c.what_you_do}”</p>}
          <IndustryPicker data={t} saveLabel="Save the industry"
            onSave={async (body) => { setD(await api(`/coach/clients/${c.id}/industry`, { method: "PUT", body })); toast("Saved"); }} />
        </div>
        <div className="panel">
          <span className="label">Go-ahead</span>
          {!t.pick.industry ? <p className="small muted">Pick the industry first.</p> : t.pick.unlocked ? (
            <>
              <p className="small">The templates are open{t.pick.unlocked_by ? ` (by ${t.pick.unlocked_by}${t.pick.unlocked_at ? `, ${day(t.pick.unlocked_at)}` : ""})` : ""}. {t.available} ready, {t.used} used.</p>
              <div className="row">
                <Busy className="btn primary" run={async () => { const r = await api(`/coach/clients/${c.id}/load`, { method: "POST" }); setResults(r.results); setD(r); toast("Done"); }}>
                  Load the ready templates for them</Busy>
                <Busy className="btn ghost" run={async () => { if (!window.confirm("Close the templates for this client?")) return; setD(await api(`/coach/clients/${c.id}/go-ahead`, { method: "POST", body: { on: false } })); }}>Close the templates</Busy>
              </div>
              <p className="small muted">Loading fills only what's empty in their hub, and each one can be undone. Win-Back and the compliance calendar are left for the owner, because they need the owner's own choices.</p>
            </>
          ) : (
            <>
              <p className="small">The owner sees their templates only after your go-ahead. One go-ahead opens all of them.</p>
              <Busy className="btn primary" run={async () => { setD(await api(`/coach/clients/${c.id}/go-ahead`, { method: "POST", body: { on: true } })); toast("Templates opened. The owner gets a notice."); }}>Give the go-ahead</Busy>
            </>
          )}
          {results && (
            <ul className="tp-list small">{results.map((r) => <li key={r.feature}><b>{r.label}</b>: {r.done ? r.note : <span className="muted">{r.note || "Not done"}</span>}</li>)}</ul>
          )}
        </div>
      </div>

      {t.pick.industry && <><span className="label">Their templates</span><FeatureStates features={t.features} linkPages={false} /></>}

      <div className="grid2" style={{ alignItems: "start" }}>
        <div className="panel">
          <span className="label">Notes for the owner</span>
          <p className="small muted">The owner sees these on their Industry templates page.</p>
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
