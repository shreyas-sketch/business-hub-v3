import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api, day, localPhone } from "../api.js";
import { Busy, Field, FormError, Sheet, useHub, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill } from "../v2.jsx";
import "../templates.css";

function AddClients({ coach, onChanged }) {
  const [q, setQ] = useState("");
  const [found, setFound] = useState(null);
  const [err, setErr] = useState("");
  const find = async () => {
    setErr("");
    try { setFound((await api(`/admin/owner-search?q=${encodeURIComponent(q.trim())}`)).owners); }
    catch (e) { setFound(null); setErr(e.message); }
  };
  const assign = async (o) => {
    setErr("");
    try {
      const d = await api(`/admin/coaches/${coach.id}/clients`, { method: "POST", body: { owner_ids: [o.id] } });
      if (!d.added) { setErr(`${o.business || o.name} wasn't added: they may already be this coach's client, or they're in someone's team.`); return; }
      onChanged(d); setFound(found.filter((x) => x.id !== o.id));
    } catch (e) { setErr(e.message); }
  };
  return (
    <div className="stack" style={{ gap: 8 }}>
      <form className="tp-search" onSubmit={(e) => { e.preventDefault(); if (q.trim().length >= 2) find(); }}>
        <input className="input" value={q} maxLength={60} placeholder="Find an owner by business, name or phone" aria-label="Find an owner" onChange={(e) => setQ(e.target.value)} />
        <button className="btn sm" type="submit" disabled={q.trim().length < 2}>Find</button>
      </form>
      <FormError msg={err} />
      {found && !found.length && <p className="small muted">Nobody found.</p>}
      {found?.map((o) => (
        <div key={o.id} className="row between tp-row">
          <span className="small"><b>{o.business || o.name}</b> · {o.name} · {localPhone(o.phone)}{o.cohort ? ` · ${o.cohort}` : ""}
            {o.signup_form ? <> · <a href={`/api/coach/clients/${o.id}/blueprint.pdf`} download>Business Blueprint (PDF)</a> · <a className="muted" href={`/api/coach/clients/${o.id}/signup-form.pdf`} download>answers only</a></> : <span className="muted"> · no sign-up form yet</span>}</span>
          <Busy className="btn sm" run={() => assign(o)}>Assign</Busy>
        </div>
      ))}
    </div>
  );
}

function CoachRow({ coach, cohorts, onChanged }) {
  const { toast } = useHub();
  const [open, setOpen] = useState(false);
  const [list, setList] = useState(null);
  const [cohort, setCohort] = useState("");
  const loadList = async () => setList((await api(`/admin/coaches/${coach.id}/clients`)).clients);
  const changed = (d) => { onChanged(d); if (open) loadList(); };
  return (
    <div className="tp-feature">
      <div className="row between">
        <div><b>{coach.name}</b> <span className="small muted">· {localPhone(coach.phone)} · added {day(coach.added_at)}</span>
          <div className="small">{coach.clients} {coach.clients === 1 ? "client" : "clients"} ({coach.direct} one by one{coach.cohorts.length ? `, plus batches ${coach.cohorts.join(", ")}` : ""})</div></div>
        <div className="row">
          <button className="btn sm" onClick={() => { setOpen(!open); if (!open) loadList(); }}>{open ? "Close" : "Clients"}</button>
          <Busy className="btn sm ghost" run={async () => {
            if (!window.confirm(`Remove ${coach.name} as a coach? They lose access to every client at once.`)) return;
            onChanged(await api(`/admin/coaches/${coach.id}`, { method: "DELETE" })); toast("Coach removed");
          }}>Remove coach</Busy>
        </div>
      </div>
      {open && (
        <div className="stack" style={{ gap: 12 }}>
          <span className="label">Give a whole event batch</span>
          <div className="row">
            <select className="select" style={{ maxWidth: 240 }} value={cohort} aria-label="Event batch" onChange={(e) => setCohort(e.target.value)}>
              <option value="">Choose a batch…</option>
              {cohorts.filter((c) => !coach.cohorts.includes(c)).map((c) => <option key={c}>{c}</option>)}
            </select>
            <Busy className="btn sm" disabled={!cohort} run={async () => { changed(await api(`/admin/coaches/${coach.id}/cohorts`, { method: "POST", body: { cohort } })); setCohort(""); }}>Give the batch</Busy>
          </div>
          {coach.cohorts.map((c) => (
            <div key={c} className="row between tp-row"><span className="small">Batch <b>{c}</b></span>
              <Busy className="btn sm ghost" run={async () => changed(await api(`/admin/coaches/${coach.id}/cohorts/${encodeURIComponent(c)}`, { method: "DELETE" }))}>Take back</Busy></div>
          ))}
          <span className="label">Add clients one by one</span>
          <AddClients coach={coach} onChanged={changed} />
          <span className="label">Their clients</span>
          {!list ? <Loading /> : !list.length ? <Empty>No clients yet.</Empty> : list.map((c) => (
            <div key={c.id} className="row between tp-row">
              <span className="small"><Link to={`/coach/clients/${c.id}`}><b>{c.business || c.name}</b></Link> · {c.name}{c.cohort ? ` · ${c.cohort}` : ""} {!c.direct && <Pill>from a batch</Pill>}</span>
              {c.direct && <Busy className="btn sm ghost" run={async () => changed(await api(`/admin/coaches/${coach.id}/clients/${c.id}`, { method: "DELETE" }))}>Take back</Busy>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** v2.5: add and remove coaches, and give them clients one by one or a whole event batch. */
export default function AdminCoaches() {
  const { toast } = useHub();
  const [d, reload] = useLoad("/admin/coaches");
  const [data, setData] = useState(null);
  const [f, setF] = useState({ name: "", phone: "" });
  const [err, setErr] = useState("");
  const view = data || d;
  return (
    <Sheet kicker="Admin · Coaches" id="AD-C1" title={<>Coaches and their <em>clients</em>.</>}
      sub="A coach logs in with their own phone number and sees only the clients given to them: their progress, and their whole hub when they open it. They can change setup content, never money, contacts, messages or plans.">
      <div className="panel">
        <span className="label">Add a coach</span>
        <div className="grid2">
          <Field label="Name"><input className="input" maxLength={80} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Phone number they log in with"><input className="input" inputMode="tel" maxLength={24} value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field>
        </div>
        <FormError msg={err} />
        <Busy className="btn primary" disabled={f.name.trim().length < 2 || f.phone.trim().length < 6} onError={(e) => setErr(e.message)}
          run={async () => { setErr(""); setData(await api("/admin/coaches", { method: "POST", body: { name: f.name.trim(), phone: f.phone.trim() } })); setF({ name: "", phone: "" }); toast("Coach added"); }}>Add the coach</Busy>
      </div>
      {!view ? <Loading /> : !view.coaches.length ? <Empty>No coaches yet.</Empty> : (
        <div className="stack">{view.coaches.map((c) => <CoachRow key={c.id} coach={c} cohorts={view.cohorts} onChanged={(x) => { setData(x); if (!x?.coaches) reload(); }} />)}</div>
      )}
    </Sheet>
  );
}
