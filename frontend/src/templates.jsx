/* v2.5: industry templates on every page, the coach's view banner, saved quotation items, Company Brain drafts. */
import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ago, api, day } from "./api.js";
import { Busy, FormError, useHub } from "./ui.jsx";
import { Pill } from "./v2.jsx";
import "./templates.css";

/** Which page shows which feature's template card. */
export const TEMPLATE_AT = {
  "/knowledge": "knowledge", "/website": "website", "/brand-kit": "brand_kit", "/sops": "sops", "/pipeline": "pipeline",
  "/quotes": "invoicing", "/money": "payment_reminders", "/inquiries": "inquiries", "/lead-response": "lead_response",
  "/win-back": "win_back", "/lead-magnet": "lead_magnet", "/social": "social", "/lead-ideas": "lead_ideas", "/prospects": "prospects",
  "/expenses": "expenses", "/compliance": "compliance", "/call-coach": "call_coach", "/key-person": "key_person", "/company-brain": "company_brain",
};

const HIDE = new Set(["ff", "rule_key", "key", "channel"]);
const LABELS = {
  offers: "Offers", ideal_customer: "Ideal customer", why_choices: "Why customers choose you", headline: "Headline", subheadline: "Under the headline",
  about: "About", cta: "Button", why: "Why us", steps: "How we work", faq: "FAQs", faqs: "FAQs", q: "Question", a: "Answer",
  one_line: "One line", tagline: "Tagline", whatsapp_intro: "WhatsApp intro", tone: "Tone of voice", dos: "Do", donts: "Don't", who: "Who buys", what: "What you sell",
  processes: "SOPs", function: "Team", title: "Title", stages: "Stages", lost_reasons: "Lost reasons", name: "Name", hint: "Hint",
  items: "Items", unit: "Unit", hsn: "HSN/SAC (suggested)", gst: "GST % (suggested)", terms: "Quotation terms", greeting: "Greeting", closing: "Closing line",
  questions: "Questions", days: "Quiet after (days)", offer_choices: "Offers to pick from", subtitle: "Under the title", intro: "Intro", sections: "Sections",
  heading: "Heading", points: "Checklist", posts: "Posts", body: "Text", ideas: "Ideas", first_step: "First step", kinds: "Kinds of businesses",
  kind: "Expense setup", categories: "Extra categories", choices: "Choices", recurrence: "Repeats", checklist: "Checklist", section: "Section",
  policies: "Policies", text: "Text", description: "Description", price: "Price",
};
const label = (k) => LABELS[k] || k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

/** Text with every "[add …]" blank marked, so the owner sees what is theirs to fill. */
export function WithBlanks({ text }) {
  const parts = String(text ?? "").split(/(\[add[^\]]*\])/g);
  return <>{parts.map((p, i) => (p.startsWith("[add") ? <mark key={i} className="tp-blank">{p}</mark> : <React.Fragment key={i}>{p}</React.Fragment>))}</>;
}

/** Any template, read-only: lists, rows and fields in plain words. */
export function Preview({ value, depth = 0 }) {
  if (value === null || value === undefined || value === "") return null;
  if (typeof value === "boolean") return <span>{value ? "Yes" : "No"}</span>;
  if (typeof value !== "object") return <span style={{ whiteSpace: "pre-wrap" }}><WithBlanks text={value} /></span>;
  if (Array.isArray(value)) {
    if (!value.length) return <span className="muted small">None</span>;
    if (value.every((v) => typeof v !== "object")) return <ul className="tp-list">{value.map((v, i) => <li key={i}><Preview value={v} /></li>)}</ul>;
    return <div className="tp-rows">{value.map((v, i) => <div key={i} className="tp-row"><Preview value={v} depth={depth + 1} /></div>)}</div>;
  }
  const keys = Object.keys(value).filter((k) => !HIDE.has(k) && value[k] !== "" && value[k] !== null && !(Array.isArray(value[k]) && !value[k].length));
  if (depth > 0 && keys.length <= 3 && keys.every((k) => typeof value[k] !== "object")) {
    return <span>{keys.map((k, i) => <span key={k} className={i ? "tp-sub" : "tp-main"}>{i ? " · " : ""}{k === "gst" ? `${value[k]}% GST` : k === "hsn" ? `HSN/SAC ${value[k]}` : <WithBlanks text={value[k]} />}</span>)}</span>;
  }
  return (
    <dl className="tp-dl">{keys.map((k) => (
      <React.Fragment key={k}><dt>{label(k)}</dt><dd><Preview value={value[k]} depth={depth + 1} /></dd></React.Fragment>
    ))}</dl>
  );
}

function Choices({ choices, value, onChange }) {
  return choices.map((c) => (
    <div key={c.key} className="stack" style={{ gap: 8 }}>
      <span className="label">{c.label}</span>
      {c.kind === "many" && c.options.map((o) => {
        const on = (value[c.key] || []).includes(o.value);
        return (
          <label key={o.value} className="tp-check">
            <input type="checkbox" checked={on} onChange={() => onChange({ ...value, [c.key]: on ? value[c.key].filter((x) => x !== o.value) : [...(value[c.key] || []), o.value] })} />
            <span>{o.label}</span>
          </label>
        );
      })}
      {c.kind === "one" && c.options.map((o) => (
        <label key={o.value} className="tp-check">
          <input type="radio" name={c.key} checked={value[c.key] === o.value} onChange={() => onChange({ ...value, [c.key]: o.value })} />
          <span>{o.label}</span>
        </label>
      ))}
      {c.kind === "dates" && c.options.map((o) => {
        const cur = (value[c.key] || {})[o.value];
        const on = cur !== undefined;
        const set = (v) => { const next = { ...(value[c.key] || {}) }; if (v === undefined) delete next[o.value]; else next[o.value] = v; onChange({ ...value, [c.key]: next }); };
        return (
          <div key={o.value} className="tp-date">
            <label className="tp-check"><input type="checkbox" checked={on} onChange={() => set(on ? undefined : "")} />
              <span>{o.label}{o.why && <small className="muted"> — {o.why}</small>}</span></label>
            {on && <input className="input" type="date" value={cur} aria-label={`Next due date for ${o.label}`} onChange={(e) => set(e.target.value)} />}
          </div>
        );
      })}
    </div>
  ));
}

const NOTE = {
  invoicing: "HSN/SAC codes and GST rates are suggestions. Please check them with your CA. You confirm each code under Saved items before it can go on a GST invoice.",
  compliance: "Only tick what applies to you. Rules differ by state and business size, so check the due dates with your CA or the department.",
  company_brain: "These go in as drafts. Your AI staff don't use a draft until you read it, fill the blanks and mark it checked.",
  website: "Fill every [add …] blank before you publish. Your website won't publish with a blank left in.",
  lead_magnet: "Fill every [add …] blank before you publish the guide.",
  knowledge: "Tick only the reasons that are true for your business.",
};

/** The preview without the lists the owner picks from below it (they'd show twice). */
const PICKED = { knowledge: "why_choices", win_back: "offer_choices", compliance: "choices" };
const shown = (c) => {
  const k = PICKED[c.feature];
  if (!k || !c.preview || !(k in c.preview)) return c.preview;
  const { [k]: _drop, ...rest } = c.preview;
  return rest;
};

/** One feature's ready-made content, on that feature's page. Nothing changes until someone presses "Use". */
export function TemplateCard({ feature, onChanged }) {
  const { me, toast, upgrade } = useHub();
  const [c, setC] = useState(null);
  const [open, setOpen] = useState(false);
  const [picks, setPicks] = useState({});
  const [err, setErr] = useState("");
  const allowed = !!me?.viewing;   // only a coach or the OwnerDesk team looking at the hub; never the owner's own team
  useEffect(() => {
    if (!allowed) return;
    let live = true;
    api(`/templates/${feature}`).then((d) => { if (live) setC(d); }).catch(() => {});
    return () => { live = false; };
  }, [feature, allowed]);
  if (!allowed || !c || ["hidden", "none", "off"].includes(c.state)) return null;
  const line = (text, action) => (
    <div className="tp-line"><span className="small muted">{text}</span>{action}</div>
  );
  if (c.state === "no_industry") return line("Ready-made content for your industry can fill this page.", <Link className="btn sm ghost" to="/templates">Pick your industry</Link>);
  if (c.state === "waiting" || c.state === "not_ready") return line(c.message, <Link className="btn sm ghost" to="/templates">Industry templates</Link>);
  if (c.state === "no_profile") return line(c.message, <Link className="btn sm ghost" to="/knowledge">Knowledge Hub</Link>);
  if (c.state === "locked") {
    const tier = me.feature_tiers?.[c.plan_feature] || "lite";
    return line(c.message, me.workspace?.role === "owner" && !me.viewing ? <button className="btn sm money" onClick={() => upgrade(tier, c.plan_feature)}>Upgrade to use</button> : <Pill>Upgrade to use</Pill>);
  }
  const use = async () => {
    setErr("");
    const r = await api(`/templates/${feature}/use`, { method: "POST", body: { choices: picks } });
    setC(r.card); setOpen(false); toast(r.summary); onChanged?.();
  };
  const undo = async () => {
    const r = await api(`/templates/${feature}/undo`, { method: "POST" });
    setC(r.card); toast("Undone. Your earlier content is back."); onChanged?.();
  };
  const head = c.state === "used"
    ? <>Industry template used {ago(c.used.at)} by {c.used.by === "you" ? "you" : `${c.used.by}${c.used.by_name ? ` (${c.used.by_name})` : ""}`}. <span className="muted">{c.used.summary}</span></>
    : <>Ready-made for <b>{c.industry_label}</b>: {c.what.charAt(0).toLowerCase() + c.what.slice(1)}.</>;
  return (
    <div className={`tp-card ${c.state === "used" ? "used" : ""}`}>
      <div className="tp-head">
        <span className="kicker">Industry template{c.state === "used" ? " · used" : ""}{c.locked ? ` · ${c.tier_name || "upgrade"}` : ""}</span>
        <p className="small">{head}</p>
        <div className="row">
          <button className="btn sm" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide" : c.state === "used" ? "See it again" : "Preview"}</button>
          {c.state === "used" && <Busy className="btn sm ghost" run={undo}>Undo</Busy>}
        </div>
      </div>
      {open && (
        <div className="tp-body">
          <p className="small muted">It fills only what's empty. Anything you've written stays as it is, and you can undo it.</p>
          {c.locked && <p className="small tp-note">{c.locked_note}</p>}
          {NOTE[feature] && <p className="small tp-note">{NOTE[feature]}</p>}
          {c.blanks?.length > 0 && <p className="small">Blanks for you to fill: {c.blanks.length}. They're marked <mark className="tp-blank">[add …]</mark>.</p>}
          {Object.keys(shown(c) || {}).length > 0 && <div className="tp-preview"><Preview value={shown(c)} /></div>}
          {c.choices?.length > 0 && <Choices choices={c.choices} value={picks} onChange={setPicks} />}
          <FormError msg={err} />
          <div className="row">
            <Busy className="btn primary" run={use} onError={(e) => setErr(e.message)}>{c.state === "used" ? "Use it again" : "Use this template"}</Busy>
            <button className="btn ghost" onClick={() => setOpen(false)}>Not now</button>
          </div>
        </div>
      )}
    </div>
  );
}

/** Wraps a page that has a template: after "Use" or "Undo" the page reloads so it shows what was filled in. */
export function TemplateSlot({ path, children }) {
  const [n, setN] = useState(0);
  const feature = TEMPLATE_AT[path];
  if (path === "/home" || path === "/dashboard") return <><IndustryPrompt />{children}</>;
  if (!feature) return children;
  return (
    <>
      <TemplateCard feature={feature} onChanged={() => setN(n + 1)} />
      <React.Fragment key={n}>{children}</React.Fragment>
    </>
  );
}

/** A coach or admin looking at a client's hub: whose hub it is, what they can change, and the way back. */
export function ViewBanner() {
  const { me } = useHub();
  if (!me?.viewing) return null;
  const v = me.viewing;
  const leave = async () => { await api("/view/exit", { method: "POST" }); window.location.href = `/coach/clients/${v.client_id}`; };
  return (
    <div className="tp-view" role="status">
      <div>
        <span className="kicker">{v.as === "coach" ? "Coach view" : "OwnerDesk team view"}</span>
        <p className="small">You're in <b>{v.business_name}</b>'s hub{v.owner_name ? ` (${v.owner_name})` : ""}. You can see everything. You can change setup content only (website text, Knowledge Hub, SOPs, brand kit, pipeline stages, quotation items, wording). You can't send messages, or touch money, contacts or plans. Every change is logged and the owner is told.</p>
      </div>
      <button className="btn sm" onClick={leave}>Back to my clients</button>
    </div>
  );
}

/** The industry and business-model picker, used by the owner, the coach and the admin team. */
export function IndustryPicker({ data, onSave, saveLabel = "Save", changeNote, children }) {
  const [industry, setIndustry] = useState(data.pick?.industry || "");
  const [model, setModel] = useState(data.pick?.model || "");
  const [q, setQ] = useState("");
  const list = data.industries.filter((i) => !q.trim() || i.label.toLowerCase().includes(q.trim().toLowerCase()));
  const chosen = data.industries.find((i) => i.key === industry);
  const changing = data.pick?.industry && data.pick.industry !== industry;
  const suggested = data.suggested && data.industries.find((i) => i.key === data.suggested);
  return (
    <div className="stack" style={{ gap: 12 }}>
      {suggested && !data.pick?.industry && (
        <p className="small">From what you do, it looks like <b>{suggested.label}</b>. <button className="btn sm ghost" onClick={() => setIndustry(suggested.key)}>Use this</button></p>
      )}
      <div className="grid2">
        <label className="field"><span className="label">Find your industry</span>
          <input className="input" value={q} maxLength={40} placeholder="Type to search, e.g. textiles" onChange={(e) => setQ(e.target.value)} /></label>
        <label className="field"><span className="label">Industry</span>
          <select className="select" value={industry} aria-label="Industry" onChange={(e) => setIndustry(e.target.value)}>
            <option value="">Choose…</option>
            {list.map((i) => <option key={i.key} value={i.key}>{i.label}</option>)}
          </select></label>
      </div>
      <label className="field"><span className="label">How you mainly do business</span>
        <select className="select" value={model} aria-label="Business model" onChange={(e) => setModel(e.target.value)}>
          <option value="">{chosen ? `Usual for this industry: ${data.models.find((m) => m.key === chosen.model)?.label}` : "Choose the industry first"}</option>
          {data.models.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
        </select></label>
      {changing && <p className="small tp-note">{changeNote || "Templates already used stay as they are. The new industry's templates are ready to use as soon as you save."}</p>}
      {children}
      <div className="row">
        <Busy className="btn primary" disabled={!industry} run={() => onSave({ industry, model: model || null })}>{saveLabel}</Busy>
      </div>
    </div>
  );
}

const STATE_WORDS = {
  ready: ["Ready to use", "on"], used: ["Used", "on"], waiting: ["Waiting for go-ahead", "warn"], not_ready: ["Being checked", ""], locked: ["Upgrade to use", "money"],
  off: ["Switched off", ""], none: ["No template", ""], no_profile: ["Fill the basics first", "warn"], no_industry: ["Pick the industry", "warn"], hidden: ["—", ""],
};

/** Every feature's template and where it is, for the owner's page and the coach's client page. A feature their plan doesn't
 *  have yet still takes its template (its page is locked, so it's put in from here), ready for the day they upgrade. */
export function FeatureStates({ features, linkPages = true, onChanged }) {
  const { toast } = useHub();
  const load = async (f) => {
    const r = await api(`/templates/${f.feature}/use`, { method: "POST", body: { choices: {} } });
    toast(r.summary); onChanged?.();
  };
  return (
    <table className="t cards">
      <thead><tr><th>Template</th><th>What it fills</th><th>Status</th>{linkPages && <th />}</tr></thead>
      <tbody>{features.map((f) => {
        const [w, k] = STATE_WORDS[f.state] || [f.state, ""];
        const choose = ["win_back", "compliance"].includes(f.feature);
        return (
          <tr key={f.feature}>
            <td><b>{f.label}</b></td>
            <td data-l="What it fills" className="small muted">{f.what}</td>
            <td data-l="Status"><Pill kind={k}>{w}</Pill>{f.locked && <> <Pill kind="money">Needs {f.tier_name || "an upgrade"}</Pill></>}
              {f.used?.by && f.used.by !== "you" && <div className="small muted">by {f.used.by}</div>}</td>
            {linkPages && <td>{["ready", "used"].includes(f.state) && (!f.locked ? <Link className="btn sm" to={f.path}>Open</Link>
              : f.state === "ready" && !choose ? <Busy className="btn sm" run={() => load(f)} onError={(e) => toast(e.message)}>Put it in</Busy>
              : f.state === "ready" ? <span className="small muted">Left for the owner to choose</span> : null)}</td>}
          </tr>
        );
      })}</tbody>
    </table>
  );
}

/** Home, for a coach or the OwnerDesk team looking at the hub: one line asking them to pick the client's industry, until they have. */
export function IndustryPrompt() {
  const { me } = useHub();
  const [d, setD] = useState(null);
  const allowed = !!me?.viewing;
  useEffect(() => { if (allowed) api("/templates").then(setD).catch(() => {}); }, [allowed]);
  if (!d || !d.templates || d.pick?.industry) return null;
  return (
    <div className="notice">
      <span className="small">Pick this client's industry and OwnerDesk gets ready-made content for their website, brand kit, SOPs, pipeline and more.</span>
      <Link className="btn sm primary" to="/templates">Pick the industry</Link>
    </div>
  );
}

// ───────────────────────── saved quotation items ─────────────────────────
const GST_CHOICES = [0, 3, 5, 12, 18, 28];

function ItemRow({ it, canConfirm, onSaved }) {
  const [f, setF] = useState({ name: it.name, unit: it.unit, hsn: it.hsn || "", gst: it.gst });
  const [err, setErr] = useState("");
  const changed = f.name !== it.name || f.unit !== it.unit || f.hsn !== (it.hsn || "") || Number(f.gst) !== Number(it.gst);
  const save = async (confirmed) => {
    setErr("");
    onSaved(await api(`/quotes/saved-items/${it.id}`, { method: "PUT", body: { ...f, gst: Number(f.gst), confirmed: confirmed || undefined } }));
  };
  return (
    <div className="tp-item">
      <input className="input" maxLength={160} value={f.name} aria-label="Item name" onChange={(e) => setF({ ...f, name: e.target.value })} />
      <input className="input" maxLength={20} value={f.unit} aria-label="Unit" onChange={(e) => setF({ ...f, unit: e.target.value })} />
      <input className="input mono" maxLength={8} inputMode="numeric" value={f.hsn} aria-label="HSN or SAC code" placeholder="HSN/SAC" onChange={(e) => setF({ ...f, hsn: e.target.value.replace(/\D/g, "") })} />
      <select className="select" value={f.gst} aria-label="GST rate" onChange={(e) => setF({ ...f, gst: Number(e.target.value) })}>
        {GST_CHOICES.map((g) => <option key={g} value={g}>{g}%</option>)}
      </select>
      <div className="tp-item-state">
        {it.hsn_confirmed && !changed ? <Pill kind="on">Code confirmed</Pill> : !f.hsn ? <Pill>No code yet</Pill> : <Pill kind="warn">Suggested, please check</Pill>}
      </div>
      <div className="row">
        {changed && <Busy className="btn sm" run={() => save(false)} onError={(e) => setErr(e.message)}>Save</Busy>}
        {canConfirm && (!it.hsn_confirmed || changed) && f.hsn.length >= 4 && (
          <Busy className="btn sm primary" run={() => save(true)} onError={(e) => setErr(e.message)}>Confirm the code</Busy>
        )}
        <Busy className="btn sm ghost" run={async () => onSaved(await api(`/quotes/saved-items/${it.id}`, { method: "DELETE" }))}>Remove</Busy>
      </div>
      <FormError msg={err} />
    </div>
  );
}

/** Items you quote often, with their HSN/SAC code. Only the business owner can confirm a code. */
export function SavedItems({ onClose }) {
  const [d, setD] = useState(null);
  const [f, setF] = useState({ name: "", unit: "nos", hsn: "", gst: 18 });
  const [err, setErr] = useState("");
  useEffect(() => { api("/quotes/saved-items").then(setD).catch((e) => setErr(e.message)); }, []);
  return (
    <div className="panel active">
      <div className="row between">
        <h2>Saved <em>items</em></h2>
        {onClose && <button className="btn sm ghost" onClick={onClose}>Close</button>}
      </div>
      <p className="small muted">Items you quote often, ready to add to a quotation or invoice. A code marked “Suggested, please check” came from an industry template or was typed in, and goes on a GST invoice only after {d?.can_confirm ? "you confirm it" : "the business owner confirms it"}. Please check codes and rates with your CA.</p>
      {!d ? <p className="muted">Loading…</p> : (
        <>
          {!d.items.length && <p className="small muted">No saved items yet.</p>}
          {d.items.map((it) => <ItemRow key={`${it.id}-${it.hsn}-${it.hsn_confirmed}`} it={it} canConfirm={d.can_confirm} onSaved={setD} />)}
          <span className="label">Add an item</span>
          <div className="tp-item">
            <input className="input" maxLength={160} value={f.name} placeholder="Item name" aria-label="New item name" onChange={(e) => setF({ ...f, name: e.target.value })} />
            <input className="input" maxLength={20} value={f.unit} aria-label="New item unit" onChange={(e) => setF({ ...f, unit: e.target.value })} />
            <input className="input mono" maxLength={8} inputMode="numeric" value={f.hsn} placeholder="HSN/SAC" aria-label="New item HSN or SAC" onChange={(e) => setF({ ...f, hsn: e.target.value.replace(/\D/g, "") })} />
            <select className="select" value={f.gst} aria-label="New item GST rate" onChange={(e) => setF({ ...f, gst: Number(e.target.value) })}>
              {GST_CHOICES.map((g) => <option key={g} value={g}>{g}%</option>)}
            </select>
            <Busy className="btn sm" disabled={!f.name.trim()} onError={(e) => setErr(e.message)}
              run={async () => { setErr(""); setD(await api("/quotes/saved-items", { method: "POST", body: { ...f, name: f.name.trim() } })); setF({ name: "", unit: "nos", hsn: "", gst: 18 }); }}>Add</Busy>
          </div>
        </>
      )}
      <FormError msg={err} />
    </div>
  );
}

/** "Add a saved item" next to "Add a line": the line keeps the item's id, so its confirmed code goes on the invoice. */
export function SavedItemPick({ onPick }) {
  const [items, setItems] = useState(null);
  useEffect(() => { api("/quotes/saved-items").then((d) => setItems(d.items)).catch(() => setItems([])); }, []);
  if (!items?.length) return null;
  return (
    <select className="select" style={{ maxWidth: 260 }} value="" aria-label="Add a saved item"
      onChange={(e) => { const it = items.find((x) => x.id === e.target.value); if (it) onPick(it); }}>
      <option value="">Add a saved item…</option>
      {items.map((it) => <option key={it.id} value={it.id}>{it.name}{it.hsn ? ` · ${it.hsn}` : ""}{it.hsn && !it.hsn_confirmed ? " (code not confirmed)" : ""}</option>)}
    </select>
  );
}

// ───────────────────────── Company Brain drafts ─────────────────────────
export function BrainDraft({ doc, onDone }) {
  const { me, toast } = useHub();
  const [text, setText] = useState(doc.text || "");
  const [err, setErr] = useState("");
  const blanks = (text.match(/\[add[^\]]*\]/g) || []).length;
  const owner = me.workspace?.role === "owner" && !me.viewing;
  return (
    <div className="stack" style={{ gap: 10 }}>
      <p className="small">This came from your industry template. Your AI staff don't use it until {owner ? "you mark it checked" : "the business owner marks it checked"}. {blanks ? `${blanks} ${blanks === 1 ? "blank is" : "blanks are"} left to fill.` : "No blanks left."}</p>
      <textarea className="textarea" rows={10} maxLength={200000} value={text} aria-label={`Text of ${doc.title}`} onChange={(e) => setText(e.target.value)} />
      <FormError msg={err} />
      <div className="row">
        <Busy className="btn sm" disabled={text === doc.text} onError={(e) => setErr(e.message)}
          run={async () => { await api(`/brain-docs/${doc.id}`, { method: "PUT", body: { text } }); toast("Saved"); onDone(); }}>Save</Busy>
        {owner && (
          <Busy className="btn sm primary" disabled={blanks > 0 || text !== doc.text} onError={(e) => setErr(e.message)}
            run={async () => { await api(`/brain-docs/${doc.id}/checked`, { method: "POST" }); toast("Checked. Your AI staff can use it now."); onDone(); }}>
            It's true for my business: mark checked</Busy>
        )}
        {text !== doc.text && <span className="small muted">Save first, then mark it checked.</span>}
      </div>
    </div>
  );
}

export const when = (iso) => (iso ? `${day(iso)} (${ago(iso)})` : "");
