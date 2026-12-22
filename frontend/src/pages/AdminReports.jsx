import React, { useState } from "react";
import { Link } from "react-router-dom";
import { day } from "../api.js";
import { Field, FormError, Sheet, useLoad } from "../ui.jsx";
import { Empty, Loading } from "../v2.jsx";
import "./admin.css";

/* Admin → Reports: what the participants did between two dates, as "x of y" for every step, who has and hasn't, and the same
   as an Excel file with one row per participant and a dated activity log. */

// A date as YYYY-MM-DD in India time, n days from today
const ist = (n = 0) => new Date(Date.now() + n * 864e5).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
const PRESETS = [["Today", () => ist()], ["7 days", () => ist(-6)], ["30 days", () => ist(-29)], ["This month", () => `${ist().slice(0, 8)}01`], ["All time", () => "2020-01-01"]];
const pct = (n, d) => (d ? Math.round((n / d) * 100) : 0);

function Names({ people, empty }) {
  if (!people.length) return <span className="small muted">{empty}</span>;
  return <div className="stack" style={{ gap: 6 }}>{people.map((p) => (
    <span key={p.id} className="small"><Link to={`/admin/owners/${p.id}`}><b>{p.business || p.name || "No name yet"}</b></Link>
      <span className="muted">{p.business && p.name ? ` · ${p.name}` : ""}{p.phone ? ` · ${p.phone}` : ""}</span></span>))}</div>;
}

function Step({ s, d, open, onToggle }) {
  const total = d.participants;
  return (
    <>
      <tr>
        <td><button type="button" className="rep-step" aria-expanded={open} onClick={onToggle}>{s.label}</button></td>
        <td data-l="In these dates"><b>{s.did}</b> <span className="muted">of {total}</span>
          <span className="rep-bar" aria-hidden="true"><i style={{ width: `${pct(s.did, total)}%` }} /></span></td>
        <td data-l="So far">{s.so_far} <span className="muted">of {total}</span></td>
        <td data-l="Times">{s.times}</td>
      </tr>
      {open && (
        <tr><td colSpan={4}>
          <div className="grid3 rep-who">
            <div className="stack"><span className="label">Did it in these dates</span><Names people={d.people.filter((p) => p.did.includes(s.key))} empty="Nobody" /></div>
            <div className="stack"><span className="label">Did it earlier</span><Names people={d.people.filter((p) => p.so_far.includes(s.key) && !p.did.includes(s.key))} empty="Nobody" /></div>
            <div className="stack"><span className="label">Not yet</span><Names people={d.people.filter((p) => !p.so_far.includes(s.key))} empty="Nobody. Everyone has done it." /></div>
          </div>
        </td></tr>
      )}
    </>
  );
}

export default function AdminReports() {
  const [start, setStart] = useState(() => ist(-6));
  const [end, setEnd] = useState(() => ist());
  const [cohort, setCohort] = useState("");
  const [who, setWho] = useState("all");
  const [open, setOpen] = useState("");
  const query = `start=${start}&end=${end}&cohort=${encodeURIComponent(cohort)}&who=${who}`;
  const [d, , err] = useLoad(`/admin/reports?${query}`);
  const [batches, setBatches] = useState([]);
  React.useEffect(() => { if (d?.batches) setBatches(d.batches); }, [d]);
  const setDate = (set) => (e) => { if (e.target.value) set(e.target.value); };
  const total = d?.participants || 0;
  return (
    <Sheet kicker="Admin · Reports" id="A-11" pillar="Admin" title={<>What participants <em>did</em>.</>}
      sub="Pick the dates and the batch. See how many participants did each thing, and who hasn't yet.">
      <div className="panel">
        <div className="row" style={{ flexWrap: "wrap" }}>
          {PRESETS.map(([label, from]) => {
            const on = start === from() && end === ist();
            return <button key={label} className={`btn sm ${on ? "primary" : "ghost"}`} onClick={() => { setStart(from()); setEnd(ist()); }}>{label}</button>;
          })}
        </div>
        <div className="rep-filters">
          <Field label="From"><input className="input" type="date" value={start} max={end} onChange={setDate(setStart)} /></Field>
          <Field label="To"><input className="input" type="date" value={end} min={start} onChange={setDate(setEnd)} /></Field>
          <Field label="Event batch">
            <select className="input" value={cohort} onChange={(e) => setCohort(e.target.value)}>
              <option value="">Everyone</option>
              {batches.map((b) => <option key={b.code} value={b.code}>{b.code}{b.name ? ` · ${b.name}` : ""}</option>)}
            </select>
          </Field>
          <Field label="Count">
            <select className="input" value={who} onChange={(e) => setWho(e.target.value)}>
              <option value="all">All accounts</option>
              <option value="new">Only accounts opened in these dates</option>
            </select>
          </Field>
        </div>
        <div className="row between" style={{ flexWrap: "wrap", gap: 8 }}>
          <span className="small muted">The Excel file has this summary, one row per participant, and a dated activity log.</span>
          {!err && <a className="btn sm primary" href={`/api/admin/reports/export.xlsx?${query}`} download>Download Excel report</a>}
        </div>
      </div>
      <FormError msg={err?.message} />
      {err ? null : !d ? <Loading /> : (
        <>
          <div className="grid3">
            <div className="panel"><span className="label">Accounts opened</span><span className="num">{d.opened}</span><span className="small muted">in these dates</span></div>
            <div className="panel"><span className="label">Participants</span><span className="num">{total}</span><span className="small muted">{who === "new" ? "opened their account in these dates" : `had an account by ${day(end)}`}</span></div>
            <div className="panel"><span className="label">Active</span><span className="num aqua">{d.active}</span><span className="small muted">of {total} did something in the hub, beyond logging in</span></div>
          </div>
          {!total ? <Empty>No participants for these dates and batch.</Empty> : (
            <>
              <div className="stack">
                <div className="row between" style={{ flexWrap: "wrap" }}><span className="label">What they did</span><span className="small muted">Press an activity to see who did it and who hasn't.</span></div>
                <table className="t cards">
                  <thead><tr><th>Activity</th><th>In these dates</th><th>So far</th><th>Times</th></tr></thead>
                  {[...new Set(d.steps.map((s) => s.group))].map((g) => (
                    <tbody key={g}>
                      <tr className="rep-group"><td colSpan={4}><span className="label">{g}</span></td></tr>
                      {d.steps.filter((s) => s.group === g).map((s) => <Step key={s.key} s={s} d={d} open={open === s.key} onToggle={() => setOpen(open === s.key ? "" : s.key)} />)}
                    </tbody>
                  ))}
                </table>
              </div>
              {d.features.length > 0 && (
                <details className="panel">
                  <summary><b>Every feature used</b> <span className="small muted">· {d.features.length} in these dates</span></summary>
                  <div className="stack" style={{ marginTop: 12, gap: 6 }}>
                    {d.features.map((f) => <div key={f.label} className="row between small"><span>{f.label}</span><span><b>{f.did}</b> <span className="muted">of {total}</span></span></div>)}
                  </div>
                </details>
              )}
              <div className="stack">
                <span className="label">Participants</span>
                <table className="t cards">
                  <thead><tr><th>Participant</th><th>Account opened</th><th>Batch</th><th>Done in these dates</th><th>Done so far</th></tr></thead>
                  <tbody>{d.people.map((p) => (
                    <tr key={p.id}>
                      <td><Link to={`/admin/owners/${p.id}`}><b>{p.business || p.name || "No name yet"}</b></Link>
                        <div className="small muted">{p.business && p.name ? `${p.name} · ` : ""}<span className="mono">{p.phone}</span></div></td>
                      <td data-l="Account opened">{day(p.opened)}</td><td data-l="Batch">{p.cohort || "—"}</td>
                      <td data-l="Done in these dates">{p.did.length} <span className="muted">of {d.steps.length}</span></td>
                      <td data-l="Done so far">{p.so_far.length} <span className="muted">of {d.steps.length}</span></td>
                    </tr>))}</tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </Sheet>
  );
}
