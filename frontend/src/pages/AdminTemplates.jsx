import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ago, day, localPhone } from "../api.js";
import { Busy, FormError, Sheet, useHub, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill, Tabs } from "../v2.jsx";
import { Preview } from "../templates.jsx";
import "../templates.css";

/** v2.5: the template library — 53 industries, who's waiting for a go-ahead, what's used, coaches' suggestions, what changed. */
export default function AdminTemplates() {
  const [tab, setTab] = useState("library");
  const [lib, reloadLib] = useLoad("/admin/templates");
  const [extra, setExtra] = useState({});
  const [q, setQ] = useState("");
  const { toast } = useHub();
  const PATHS = { waiting: "/admin/templates/waiting", usage: "/admin/templates/usage", suggestions: "/admin/templates/suggestions", changes: "/admin/changes" };
  const load = (t) => PATHS[t] && api(PATHS[t]).then((x) => setExtra((e) => ({ ...e, [t]: x }))).catch(() => {});
  useEffect(() => { load(tab); }, [tab]);  // eslint-disable-line react-hooks/exhaustive-deps
  const { waiting, usage, suggestions: sug, changes } = extra;
  const reloadW = () => load("waiting");
  const setSug = (x) => setExtra((e) => ({ ...e, suggestions: x }));
  if (!lib) return <Sheet kicker="Admin · Industry templates" id="AD-T1" title="Loading…"><Loading /></Sheet>;
  const live = lib.industries.filter((i) => i.status === "live").length;
  const rows = lib.industries.filter((i) => !q.trim() || i.label.toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <Sheet kicker="Admin · Industry templates" id="AD-T1" title={<>{live} of {lib.industries.length} industries <em>live</em>.</>}
      sub="Every industry's content starts as a Draft. A super admin reads the preview and presses “Make live”. Owners only ever see live templates, and only after their coach's go-ahead.">
      {!lib.can_edit && <p className="small tp-note">You can see everything here. Editing templates and making them live is for super admins.</p>}
      <Tabs tabs={[["library", "Library"], ["waiting", `Waiting for go-ahead · ${lib.waiting}`], ["usage", "Used"], ["suggestions", `Coaches' suggestions · ${lib.suggestions_open}`], ["changes", "Changes in owners' hubs"]]}
        value={tab} onChange={setTab} />
      {tab === "library" && (
        <>
          <input className="input" value={q} maxLength={40} placeholder="Find an industry" aria-label="Find an industry" onChange={(e) => setQ(e.target.value)} />
          <table className="t cards">
            <thead><tr><th>Industry</th><th>Status</th><th>Templates</th><th>Owners</th><th /></tr></thead>
            <tbody>{rows.map((i) => (
              <tr key={i.key}>
                <td><b>{i.label}</b>{!i.on && <> <Pill>Switched off</Pill></>}{i.special && <div className="small tp-note">Special rules: review before live</div>}</td>
                <td data-l="Status">{i.status === "live" ? <Pill kind="on">Live</Pill> : <Pill>Draft</Pill>}
                  {i.live_by && <div className="small muted">{i.status === "live" ? "by" : "last change by"} {i.live_by}{i.reviewed_by ? ` · checked by ${i.reviewed_by}` : ""}</div>}</td>
                <td data-l="Templates" className="small">{i.templates} templates{i.edited ? ` · ${i.edited} edited` : ""}</td>
                <td data-l="Owners" className="small">{i.owners} picked it · {i.uses} uses</td>
                <td><Link className="btn sm" to={`/admin/templates/${i.key}`}>Preview</Link></td>
              </tr>
            ))}</tbody>
          </table>
        </>
      )}
      {tab === "waiting" && (!waiting?.owners ? <Loading /> : !waiting.owners.length ? <Empty>Nobody is waiting.</Empty> : (
        <table className="t cards">
          <thead><tr><th>Owner</th><th>Industry</th><th>Coach</th><th>Waiting since</th><th /></tr></thead>
          <tbody>{waiting.owners.map((o) => (
            <tr key={o.id}>
              <td><b>{o.business || o.name}</b><div className="small muted">{o.name} · {localPhone(o.phone)} · {o.plan}{o.city ? ` · ${o.city}` : ""}</div></td>
              <td data-l="Industry" className="small">{o.industry} · {o.model}</td>
              <td data-l="Coach" className="small">{o.coaches.length ? o.coaches.join(", ") : <span className="muted">No coach: yours to clear</span>}</td>
              <td data-l="Waiting since" className="small muted">{o.picked_at ? ago(o.picked_at) : ""}</td>
              <td><div className="row">
                <Link className="btn sm ghost" to={`/coach/clients/${o.id}`}>Open</Link>
                <Busy className="btn sm primary" run={async () => { await api(`/coach/clients/${o.id}/go-ahead`, { method: "POST", body: { on: true } }); toast("Go-ahead given"); reloadW(); reloadLib(); }}>Give the go-ahead</Busy>
              </div></td>
            </tr>
          ))}</tbody>
        </table>
      ))}
      {tab === "usage" && (!usage?.rows ? <Loading /> : !usage.rows.length ? <Empty>No templates used yet.</Empty> : (
        <table className="t cards">
          <thead><tr><th>Industry</th><th>Template</th><th>Used</th></tr></thead>
          <tbody>{usage.rows.map((r, i) => <tr key={i}><td>{r.industry}</td><td data-l="Template">{r.feature}</td><td data-l="Used">{r.uses}</td></tr>)}</tbody>
        </table>
      ))}
      {tab === "suggestions" && (!sug?.suggestions ? <Loading /> : !sug.suggestions.length ? <Empty>No suggestions.</Empty> : sug.suggestions.map((s) => (
        <div key={s.id} className="tp-feature">
          <div className="row between"><span className="small"><b>{s.industry_label}</b> · {s.feature_label} · from {s.by_name} · {ago(s.at)}</span>
            {s.status === "open" ? (lib.can_edit && <Busy className="btn sm" run={async () => setSug(await api(`/admin/templates/suggestions/${s.id}/done`, { method: "POST" }))}>Mark done</Busy>) : <Pill kind="on">Done</Pill>}</div>
          <p className="small" style={{ margin: 0, whiteSpace: "pre-wrap" }}>{s.text}</p>
          <Link className="small" to={`/admin/templates/${s.industry}`}>Open the {s.industry_label} templates</Link>
        </div>
      )))}
      {tab === "changes" && (!changes?.rows ? <Loading /> : !changes.rows.length ? <Empty>No changes yet.</Empty> : (
        <table className="t cards">
          <thead><tr><th>When</th><th>Who</th><th>What</th></tr></thead>
          <tbody>{changes.rows.map((a) => (
            <tr key={a.id}><td className="small muted">{day(a.at)} · {ago(a.at)}</td><td data-l="Who" className="small">{a.by_name} <Pill>{a.by_level}</Pill></td>
              <td data-l="What" className="small">{a.detail?.text || a.detail?.path || a.action}{a.client && <> · <Link to={`/coach/clients/${a.client}`}>client</Link></>}</td></tr>
          ))}</tbody>
        </table>
      ))}
    </Sheet>
  );
}

// ───────────────────────── editing one template, keeping its shape ─────────────────────────
const blankLike = (v) => (typeof v === "string" ? "" : typeof v === "number" ? 0 : typeof v === "boolean" ? false : Array.isArray(v) ? [] : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, blankLike(x)])) : v);

function Edit({ value, onChange, name }) {
  if (typeof value === "string") {
    return value.length > 70 || value.includes("\n")
      ? <textarea className="textarea" rows={Math.min(8, Math.max(2, Math.ceil(value.length / 80)))} value={value} aria-label={name} onChange={(e) => onChange(e.target.value)} />
      : <input className="input" value={value} aria-label={name} onChange={(e) => onChange(e.target.value)} />;
  }
  if (typeof value === "number") return <input className="input" type="number" step="any" value={value} aria-label={name} onChange={(e) => onChange(Number(e.target.value))} />;
  if (typeof value === "boolean") return <input type="checkbox" checked={value} aria-label={name} onChange={(e) => onChange(e.target.checked)} />;
  if (value === null || value === undefined) return <span className="small muted">—</span>;
  if (Array.isArray(value)) {
    return (
      <div className="tp-edit-group">
        {value.map((v, i) => (
          <div key={i} className="tp-edit-row">
            <Edit value={v} name={`${name} ${i + 1}`} onChange={(x) => onChange(value.map((y, j) => (j === i ? x : y)))} />
            <button className="btn sm ghost" type="button" aria-label={`Remove ${name} ${i + 1}`} onClick={() => onChange(value.filter((_, j) => j !== i))}>×</button>
          </div>
        ))}
        {value.length > 0 && <button className="btn sm" type="button" style={{ justifySelf: "start" }} onClick={() => onChange([...value, blankLike(value[0])])}>Add one</button>}
      </div>
    );
  }
  return (
    <div className="tp-edit-group">
      {Object.entries(value).map(([k, v]) => (
        <label key={k} className="field"><span className="label">{k.replace(/_/g, " ")}</span>
          <Edit value={v} name={k} onChange={(x) => onChange({ ...value, [k]: x })} /></label>
      ))}
    </div>
  );
}

function FeatureBlock({ f, industry, model, canEdit, onSaved }) {
  const [editing, setEditing] = useState(null);
  const [err, setErr] = useState("");
  const qs = model ? `?model=${model}` : "";
  if (!f.content) return <div className="tp-feature"><b>{f.label}</b><span className="small muted">No template for this industry (on purpose).</span></div>;
  return (
    <div className="tp-feature">
      <div className="row between">
        <span><b>{f.label}</b> <span className="small muted">· Day {f.phase} · {f.version === "written" || !String(f.version).startsWith("edit") ? "as written" : `edited (${f.version})`}</span>
          {f.blanks.length > 0 && <> <Pill kind="warn">{f.blanks.length} blanks for owners</Pill></>}</span>
        {canEdit && !editing && <div className="row">
          <button className="btn sm" onClick={() => { setErr(""); setEditing(JSON.parse(JSON.stringify(f.content))); }}>Edit the words</button>
          {String(f.version).startsWith("edit") && <Busy className="btn sm ghost" run={async () => onSaved(await api(`/admin/templates/${industry}/${f.feature}${qs}`, { method: "DELETE" }))}>Back to the written one</Busy>}
        </div>}
      </div>
      {editing ? (
        <div className="tp-edit">
          <p className="small muted">Change the words only. Keep the placeholders like {"{business_name}"} and {"{city}"}, and the [add …] blanks for what only the owner knows. Never put a real customer's name, number or message in a template.</p>
          <Edit value={editing} name={f.label} onChange={setEditing} />
          <FormError msg={err} />
          <div className="row">
            <Busy className="btn primary" onError={(e) => setErr(e.message)} run={async () => { onSaved(await api(`/admin/templates/${industry}/${f.feature}${qs}`, { method: "PUT", body: { content: editing } })); setEditing(null); }}>Save{model ? ` for ${model}` : " for every business model"}</Busy>
            <button className="btn ghost" onClick={() => setEditing(null)}>Cancel</button>
          </div>
        </div>
      ) : <div className="tp-preview"><Preview value={f.content} /></div>}
    </div>
  );
}

/** One industry: every template as owners would get it, editing (super admins), and Make live. */
export function AdminTemplateIndustry() {
  const { key } = useParams();
  const { toast } = useHub();
  const [model, setModel] = useState("");
  const [d, setD] = useState(null);
  const [lib] = useLoad("/admin/templates");
  const [reviewer, setReviewer] = useState("");
  const [label, setLabel] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => { api(`/admin/templates/${key}${model ? `?model=${model}` : ""}`).then((x) => { setD(x); setLabel(x.industry.label); }).catch((e) => setErr(e.message)); }, [key, model]);
  if (!d) return <Sheet kicker="Admin · Industry templates" id="AD-T2" title={err || "Loading…"}>{err ? <Link className="btn" to="/admin/templates">Back</Link> : <Loading />}</Sheet>;
  const ind = d.industry;
  const canEdit = d.can_edit;
  const live = d.status === "live";
  return (
    <Sheet kicker="Admin · Industry templates" id="AD-T2" title={<>{ind.label}: <em>{live ? "live" : "draft"}</em>.</>}
      sub={`What an owner in ${ind.label} gets, before their own details fill the placeholders. Usual business model: ${d.models.find((m) => m.key === ind.model)?.label}.`}
      actions={<Link className="btn ghost" to="/admin/templates">All industries</Link>}>
      {ind.special && <div className="notice"><span className="small"><b>Special rules.</b> {ind.special}</span></div>}
      <div className="panel">
        <div className="row between" style={{ flexWrap: "wrap" }}>
          <label className="field" style={{ minWidth: 240 }}><span className="label">Show it for</span>
            <select className="select" value={model} onChange={(e) => setModel(e.target.value)}>
              <option value="">The usual business model</option>
              {d.models.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
            </select></label>
          <span className="small muted">{live ? `Live${d.live_by ? ` · by ${d.live_by}` : ""}${d.reviewed_by ? ` · checked by ${d.reviewed_by}` : ""}` : "Draft: owners don't see it"}</span>
        </div>
        {canEdit && (
          <div className="stack" style={{ gap: 10 }}>
            {!live && ind.special && (
              <label className="field"><span className="label">Who checked it (a person who knows the law or the trade)</span>
                <input className="input" maxLength={80} value={reviewer} onChange={(e) => setReviewer(e.target.value)} /></label>
            )}
            <FormError msg={err} />
            <div className="row">
              {live ? <Busy className="btn ghost" run={async () => { setD({ ...(await api(`/admin/templates/${key}/live`, { method: "POST", body: { on: false } })), can_edit: true }); toast("Back to draft"); }}>Back to draft</Busy>
                : <Busy className="btn primary" disabled={!!ind.special && reviewer.trim().length < 2} onError={(e) => setErr(e.message)}
                    run={async () => { setErr(""); setD({ ...(await api(`/admin/templates/${key}/live`, { method: "POST", body: { on: true, reviewed_by: reviewer.trim() } })), can_edit: true }); toast(`${ind.label} is live`); }}>Make live</Busy>}
            </div>
            <span className="label">The industry's name and switch</span>
            <div className="row">
              <input className="input" style={{ maxWidth: 320 }} maxLength={60} value={label} aria-label="Industry name" onChange={(e) => setLabel(e.target.value)} />
              <Busy className="btn sm" disabled={label.trim().length < 2 || label === ind.label} run={async () => { await api(`/admin/industries/${key}`, { method: "PUT", body: { label: label.trim() } }); toast("Renamed"); setD({ ...d, industry: { ...ind, label: label.trim() } }); }}>Rename</Busy>
              <Busy className="btn sm ghost" run={async () => { await api(`/admin/industries/${key}`, { method: "PUT", body: { on: !ind.on } }); setD({ ...d, industry: { ...ind, on: !ind.on } }); toast(ind.on ? "Hidden from the industry list" : "Back in the list"); }}>
                {ind.on ? "Hide from the list" : "Show in the list"}</Busy>
            </div>
          </div>
        )}
      </div>
      <div className="stack">
        {d.features.map((f) => <FeatureBlock key={`${f.feature}-${f.version}-${model}`} f={f} industry={key} model={model} canEdit={canEdit} onSaved={(x) => { setD({ ...x, can_edit: canEdit }); toast("Saved"); }} />)}
      </div>
      {lib && <p className="small muted">{lib.industries.find((i) => i.key === key)?.owners || 0} owners picked this industry.</p>}
    </Sheet>
  );
}
