import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ago, api } from "../api.js";
import { Busy, Copy, Field, FormError, LoadError, Sheet, Switch, canAct, useHub, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill, Tabs } from "../v2.jsx";
import TemplatePicker from "../components/Templates.jsx";
import QuoteStatus from "../components/QuoteStatus.jsx";
import "./inquiries.css";

const STATUS = { new: "New", proposal_sent: "Proposal sent", in_pipeline: "In pipeline" };
// iPhone and iPad can't share from WhatsApp into a web app (no Web Share Target on iOS): there, pasting is the main way in
const IOS = typeof navigator !== "undefined" && (/iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1));
const STATUS_KIND = { new: "warn", proposal_sent: "on", in_pipeline: "off" };

/** Settings: the inquiry address, and what goes out on its own. */
function Setup({ s, reload }) {
  const { me, toast } = useHub();
  const owner = canAct(me, "owner");
  const save = async (body, msg) => { await api("/inquiries/settings", { method: "PUT", body }); toast(msg); reload(); };
  if (!s) return null;
  return (
    <div className="panel stack inq-setup">
      <span className="label">Your inquiry email address</span>
      {s.address
        ? <div className="row"><code className="inq-addr">{s.address}</code><Copy text={s.address} /></div>
        : <p className="small muted">Email inquiries aren't set up on this hub yet. Website, lead magnet and WhatsApp inquiries still come in here.</p>}
      {s.address && <p className="small muted">Put it on your website or visiting card, or set your Gmail or Outlook to forward inquiry emails to it. Each email becomes an inquiry here.</p>}
      {owner ? (
        <div className="stack" style={{ gap: 8 }}>
          <Switch checked={s.auto_email} label="Reply to email inquiries automatically with the proposal"
            onChange={(v) => save({ auto_email: v }, v ? "Email inquiries get the proposal automatically" : "Proposals wait for you")} />
          <span className="hint">
            The proposal uses only what's in your Knowledge Hub — a price only if you wrote it there. Replies come to {s.reply_to || "your email (add it in your Knowledge Hub)"}.
            {" "}At most {s.daily_limit} a day, one per customer a day; one with a link always waits for you.{s.email_ready ? "" : " Email isn't set up on this hub yet, so nothing can go out until it is."}
          </span>
          <Switch checked={s.auto_web} label="Also write a proposal for website and lead magnet inquiries"
            onChange={(v) => save({ auto_web: v }, v ? "Website inquiries get a proposal too" : "Website inquiries: no automatic proposal")} />
          <span className="hint">Each proposal uses 1 AI token. WhatsApp proposals always wait for you to tap Send.</span>
          {s.followups?.available && (
            <>
              <Switch checked={s.followups.on} label={`Follow up on every inquiry — day ${s.followups.days.join(", ").replace(/, (\d+)$/, " and $1")}`}
                onChange={async (v) => { await api("/agents/followup", { method: "PATCH", body: { on: v } }); toast(v ? "Follow-ups on" : "Follow-ups off"); reload(); }} />
              <span className="hint">All of them are written when the inquiry comes in (1 AI token). Each waits here for you to tap Send on WhatsApp. It stops as soon as you mark the inquiry won or lost.{s.followups.opt_in && !s.followups.on ? " It's off until you switch it on." : ""}</span>
            </>
          )}
        </div>
      ) : <p className="small muted">The owner chooses what goes out on its own.</p>}
    </div>
  );
}

/** A WhatsApp inquiry pasted or shared into the hub. */
function Paste({ prefill, onDone, autoQuote }) {
  const pick = (t) => (String(t || "").match(/(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}/) || [""])[0];
  const [f, setF] = useState({ name: "", phone: pick(prefill), message: prefill || "" });
  const [err, setErr] = useState("");
  const { toast } = useHub();
  const fromClipboard = async () => {
    try {
      const t = (await navigator.clipboard.readText()).trim();
      if (!t) { setErr("Nothing copied yet. In WhatsApp, press and hold the message, tap Copy, then come back."); return; }
      setF((cur) => ({ ...cur, message: t.slice(0, 3000), phone: cur.phone || pick(t) }));
      setErr("");
    } catch { setErr("Your phone didn't allow pasting from here. Press and hold in the message box below, then tap Paste."); }
  };
  return (
    <div className="panel stack">
      <span className="label">{IOS ? "Paste a WhatsApp inquiry" : "New WhatsApp inquiry"}</span>
      <p className="small muted">{IOS
        ? "In WhatsApp, press and hold the customer's message and tap Copy. Come back here and tap Paste the message. Add their number and the hub writes a proposal you send with one tap."
        : "Paste the customer's message and number. The hub writes a proposal you send from your own WhatsApp with one tap."}</p>
      {navigator.clipboard?.readText && <button type="button" className={`btn ${IOS ? "primary" : "sm"}`} onClick={fromClipboard}>Paste the message</button>}
      <div className="inq-grid">
        <Field label="Customer's name"><input className="input" value={f.name} maxLength={80} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="WhatsApp number"><input className="input" inputMode="tel" value={f.phone} maxLength={24} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field>
      </div>
      <Field label="Their message"><textarea className="input" rows={4} value={f.message} maxLength={3000} onChange={(e) => setF({ ...f, message: e.target.value })} /></Field>
      <FormError msg={err} />
      <div className="row">
        <Busy className="btn primary ai" onError={setErr} disabled={!f.phone || f.message.trim().length < 2} run={async () => {
          await api("/inquiries/whatsapp", { method: "POST", body: f });
          toast("Added. The proposal is being written.");
          setF({ name: "", phone: "", message: "" });
          onDone();
        }}>Add inquiry</Busy>
        <span className="small muted">{autoQuote ? "Uses 2 AI tokens: 1 for the proposal, 1 for a draft quotation." : "Uses 1 AI token."}</span>
      </div>
    </div>
  );
}

function Proposal({ it, reload }) {
  const { me, toast } = useHub();
  const manager = canAct(me, "manager");
  const p = it.proposal;
  const [open, setOpen] = useState(false);
  const tr = it.template_reply;
  // a ready message instead of the AI's words: no AI token; sending it withdraws the proposal waiting in the Send list
  const template = manager && it.phone && (
    <TemplatePicker name={it.name} phone={it.phone} label={tr ? "Send another template" : "Use a template"}
      onSend={async (id, text) => { const r = await api(`/inquiries/${it.id}/template`, { method: "POST", body: { template: id, text } }); toast("Sent from your WhatsApp"); reload(); return r; }} />
  );
  const sentTemplate = tr && (
    <div className="row between">
      <span className="small"><b className="ok-text">Ready message sent on WhatsApp</b> · {ago(tr.at)}</span>
      <button className="btn sm ghost" onClick={() => setOpen(!open)}>{open ? "Hide" : "Read it"}</button>
    </div>
  );
  if (tr && (!p || p.approval_status !== "sent")) {
    return <div className="stack inq-prop">{sentTemplate}{open && <div className="prompt">{tr.text}</div>}{template && <div className="row">{template}</div>}</div>;
  }
  if (!p && it.status !== "new") return null;   // already being handled in the pipeline
  if (!p && it.proposal_writing) return <div className="row small muted" aria-live="polite">Writing the proposal… it shows here in a few seconds.</div>;
  const writeOne = manager && <Busy className="btn sm ghost ai" run={async () => { await api(`/inquiries/${it.id}/proposal`, { method: "POST" }); reload(); }}>Write one</Busy>;
  if (!p) return <div className="row small muted">No proposal for this one. {writeOne}{template}</div>;
  if (p.status === "skipped") return <div className="row small muted">No automatic reply: {p.why} {writeOne}{template}</div>;
  const text = it.email && p.email_text ? p.email_text : p.whatsapp_text;
  return (
    <div className="stack inq-prop">
      <div className="row between">
        <span className="small">
          {p.written_by === "template" ? "A short reply asking what they need" : p.matched ? `Proposal: ${(p.offers || []).join(", ")}` : "Questions to understand the need"}
          {p.status === "sent" ? <> · <b className="ok-text">emailed {ago(p.sent_at)}</b></> : null}
          {p.approval_status === "sent" ? <> · <b className="ok-text">sent on WhatsApp</b></> : null}
          {p.replied_at ? <> · <b>they replied</b></> : null}
        </span>
        <button className="btn sm ghost" onClick={() => setOpen(!open)}>{open ? "Hide" : "Read it"}</button>
      </div>
      {open && <div className="prompt">{p.subject && it.email ? <><b>{p.subject}</b>{"\n\n"}</> : null}{text}</div>}
      {p.held && <span className="small" style={{ color: "var(--amber)" }}>{p.held}</span>}
      {p.send_error && <span className="small" style={{ color: "var(--amber)" }}>Not emailed: {p.send_error}</span>}
      {manager && <div className="row">
        {it.email && p.status !== "sent" && (
          <Busy className="btn sm primary" run={async () => { await api(`/inquiries/${it.id}/send-email`, { method: "POST" }); toast(`Emailed to ${it.email}`); reload(); }}>Send email</Busy>
        )}
        {it.phone && p.approval_id && p.approval_status === "pending" && (
          <Busy className="btn sm primary" run={async () => {
            const w = window.open("", "_blank");
            const r = await api(`/inquiries/${it.id}/whatsapp`, { method: "POST" });
            if (w) w.location = r.link; else window.location.href = r.link;
            reload();
          }}>Send on WhatsApp</Busy>
        )}
        <Copy text={text || ""} label="Copy" className="btn sm ghost" />
        <Busy className="btn sm ghost ai" run={async () => { await api(`/inquiries/${it.id}/proposal`, { method: "POST" }); toast("Written again"); reload(); }}>Write again</Busy>
        {template}
      </div>}
    </div>
  );
}

const when = (iso) => new Date(iso).toLocaleString("en-IN", { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

/** v2.4 Lead research: the short brief on this inquiry (who they are, what they asked, 3 questions, a first line), or the button. */
function Brief({ it, brief, info, reload }) {
  const { toast } = useHub();
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState("");
  if (!info) return null;
  const research = info.can_research && (
    <Busy className="btn sm ghost ai" onError={setErr} run={async () => {
      const r = await api(`/leads/${it.id}/brief`, { method: "POST" });
      toast(r.brief?.status === "done" ? "Brief written" : "Nothing useful to add: 3 questions are ready, no token used");
      setOpen(true);
      reload();
    }}>{brief ? "Research again" : "Research this lead"} · 1 AI token</Busy>);
  if (!brief || brief.status === "failed") {
    return (
      <div className="row small">
        <span className="muted">{brief ? "The brief couldn't be written." : "No brief yet."}</span>{research}
        <FormError msg={err} />
      </div>
    );
  }
  return (
    <div className="stack inq-brief">
      <div className="row between">
        <span className="small"><span className="inq-by">By OwnerDesk</span> <b>Brief</b> · {brief.looked_up ? "from their website" : "from their message only"}</span>
        <button className="btn sm ghost" onClick={() => setOpen(!open)}>{open ? "Hide" : "Read it"}</button>
      </div>
      {open && (
        <div className="stack" style={{ gap: 8 }}>
          <div>{brief.who.split("\n").map((l, i) => <p key={i} className="small">{l}</p>)}
            {(brief.sources || []).map((s) => <a key={s.url} className="small" href={s.url} target="_blank" rel="noopener noreferrer nofollow">{s.label}: {s.url.replace(/^https?:\/\//, "")}</a>)}
            {brief.note && <p className="small muted">{brief.note}</p>}</div>
          {brief.status === "done" && <div>{brief.asking.split("\n").map((l, i) => <p key={i} className="small">{l}</p>)}</div>}
          <div><span className="label">3 questions for the first call</span><ol>{brief.questions.map((q) => <li key={q} className="small">{q}</li>)}</ol></div>
          {brief.first_line && <div className="row"><span className="small prompt" style={{ flex: "1 1 220px" }}>{brief.first_line}</span><Copy text={brief.first_line} label="Copy" className="btn sm ghost" /></div>}
          <div className="row">{research}</div>
          <FormError msg={err} />
        </div>
      )}
    </div>
  );
}

/** The follow-up automation's message for this inquiry: send it from here with one tap, or skip it. */
function FollowUp({ it, reload }) {
  const { me, toast } = useHub();
  const [open, setOpen] = useState(false);
  const f = it.followups;
  if (!f || (!f.ready && !f.next_at && !f.sent && !f.later?.length)) return null;
  const manager = canAct(me, "manager") && me.features?.approvals;
  return (
    <div className="stack inq-prop">
      <div className="row between">
        <span className="small">
          {f.ready ? <b>Follow-up {f.ready.n} of {f.ready.of} is ready</b> : f.next_at ? `Next follow-up ${when(f.next_at)}` : null}
          {f.sent ? <>{f.ready || f.next_at ? " · " : ""}<b className="ok-text">{f.sent} sent</b></> : null}
        </span>
        {f.ready && <button className="btn sm ghost" onClick={() => setOpen(!open)}>{open ? "Hide" : "Read it"}</button>}
      </div>
      {f.ready && open && <div className="prompt">{f.ready.text}</div>}
      {f.later?.length > 0 && (
        <details>
          <summary className="small">Already written for later: day {f.later.map((x) => x.day).join(" and day ")}</summary>
          <div className="stack" style={{ marginTop: 8 }}>
            {f.later.map((x) => <div key={x.n}><span className="small muted">Day {x.day}: comes to your Send list that day</span><div className="prompt">{x.text}</div></div>)}
          </div>
        </details>
      )}
      {f.ready && manager && it.phone && (
        <div className="row">
          <Busy className={`btn sm ${f.ready.opened ? "" : "primary"}`} run={async () => {
            const w = window.open("", "_blank");
            const r = await api(`/approvals/${f.ready.id}/opened`, { method: "POST" });   // opened, not sent: asked below
            if (w) w.location = r.link; else window.location.href = r.link;
            reload();
          }}>{f.ready.opened ? "Open WhatsApp again" : "Send on WhatsApp"}</Busy>
          {f.ready.opened && <Busy className="btn sm primary" run={async () => {
            await api(`/approvals/${f.ready.id}/own`, { method: "POST" });
            toast("Marked as sent"); reload();
          }}>Yes, it's sent</Busy>}
          <Copy text={f.ready.text} label="Copy message" className="btn sm ghost" />
          <Busy className="btn sm ghost" run={async () => { await api(`/approvals/${f.ready.id}/skip`, { method: "POST" }); toast("Skipped"); reload(); }}>Skip this one</Busy>
        </div>
      )}
    </div>
  );
}

/** An inquiry someone sent to try the form: out of the list and every number, with what was waiting to go to them withdrawn. */
function MarkTest({ it, reload }) {
  const { toast, refresh } = useHub();
  return (
    <Busy className="btn sm ghost" run={async () => {
      await api(`/inquiries/${it.id}/test`, { method: "POST", body: { test: true } });
      toast("Moved to Tests. It no longer counts in your numbers"); reload(); refresh();
    }}>This was a test</Busy>
  );
}

function Tests({ items, reload }) {
  const { me, toast, refresh } = useHub();
  return (
    <div className="stack">
      <p className="small muted">These don't count in your numbers, and nothing more goes to them. Moving one back doesn't restart its follow-ups.</p>
      {items.map((t) => (
        <div key={t.id} className="panel stack inq-item">
          <div className="row between">
            <div className="stack" style={{ gap: 2 }}>
              <b>{t.name || t.email || t.phone}</b>
              <span className="small muted">{[t.phone, t.email].filter(Boolean).join(" · ")}</span>
            </div>
            <div className="row" style={{ gap: 6 }}><Pill>{t.channel_label}</Pill><Pill kind="off">Test</Pill><span className="small muted">{ago(t.created_at)}</span></div>
          </div>
          {t.message && <p className="inq-msg">{t.message}</p>}
          {canAct(me, "manager") && <div className="row"><Busy className="btn sm ghost" run={async () => {
            await api(`/inquiries/${t.id}/test`, { method: "POST", body: { test: false } });
            toast("Moved back to your inquiries"); reload(); refresh();
          }}>Not a test: move it back</Busy></div>}
        </div>
      ))}
    </div>
  );
}

export default function Inquiries() {
  const { me, refresh } = useHub();
  const loc = useLocation();
  const nav = useNavigate();
  const shared = useMemo(() => {
    if (!loc.pathname.endsWith("/new")) return null;
    const q = new URLSearchParams(loc.search);
    return [q.get("title"), q.get("text"), q.get("url")].filter(Boolean).join("\n").trim();
  }, [loc.pathname, loc.search]);
  const [tab, setTab] = useState("all");
  const [data, reload, err] = useLoad("/inquiries");
  const [s, reloadS] = useLoad(canAct(me, "manager") ? "/inquiries/settings" : "/inquiries");
  const [briefs, setBriefs] = useState(null);       // v2.4 Lead research: {items: {lead id: brief}, auto_on, can_research…}
  const loadBriefs = useCallback(() => (me.features?.lead_brief ? api("/leads/briefs").then(setBriefs).catch(() => {}) : Promise.resolve()), [me.features?.lead_brief]);
  useEffect(() => { loadBriefs(); }, [loadBriefs]);
  const [paste, setPaste] = useState(!!shared);
  useEffect(() => { if (shared) setPaste(true); }, [shared]);
  // proposals and draft quotations are written in the background: look again every few seconds while one is being written
  const writing = (data?.items || []).some((i) => i.proposal_writing || i.quote?.state === "drafting");
  useEffect(() => {
    const t = setInterval(() => { if (document.visibilityState === "visible") reload(); }, writing ? 3000 : 15000);
    return () => clearInterval(t);
  }, [reload, writing]);
  // the proposal and quotation spend their tokens in the background: show the new count once they're written
  const wasWriting = useRef(false);
  useEffect(() => { if (wasWriting.current && !writing) refresh(); wasWriting.current = writing; }, [writing, refresh]);
  // v2.4: briefs are written in the background too; look for new ones every 15 seconds (on their own clock, so the quick
  // look while a proposal is being written doesn't also re-read every brief)
  useEffect(() => { const t = setInterval(() => { if (document.visibilityState === "visible") loadBriefs(); }, 15000); return () => clearInterval(t); }, [loadBriefs]);
  const tests = data?.tests || [];
  const showTests = tab === "tests" && tests.length > 0;
  const items = (data?.items || []).filter((i) => tab === "all" || tab === "tests" || i.status === tab);
  const c = data?.counts || {};
  return (
    <Sheet kicker="Systems · Inquiries" id="SY-12" pillar="Systems"
      title={c.new ? <>{c.new} {c.new === 1 ? "inquiry" : "inquiries"} <em>waiting</em>.</> : <>Every inquiry, <em>answered</em>.</>}
      sub="Website, lead magnet, email and WhatsApp inquiries in one place, each with a proposal written from your Knowledge Hub."
      actions={<button className={`btn${IOS && !paste ? " primary" : ""}`} onClick={() => { setPaste(!paste); if (shared) nav("/inquiries", { replace: true }); }}>
        {paste ? "Close" : IOS ? "Paste a WhatsApp inquiry" : "New WhatsApp inquiry"}</button>}>
      {paste && <Paste prefill={shared || ""} autoQuote={!!s?.auto_quote} onDone={() => { setPaste(false); if (shared) nav("/inquiries", { replace: true }); reload(); }} />}
      {canAct(me, "manager") && s && s.address !== undefined && <Setup s={s} reload={reloadS} />}
      <Tabs value={tab === "tests" && !tests.length ? "all" : tab} onChange={setTab} tabs={[["all", "All"], ["new", `New${c.new ? ` · ${c.new}` : ""}`], ["proposal_sent", "Proposal sent"], ["in_pipeline", "In pipeline"], ...(tests.length ? [["tests", `Tests · ${tests.length}`]] : [])]} />
      {!data ? (err ? <LoadError err={err} /> : <Loading />) : showTests ? <Tests items={tests} reload={reload} /> : !items.length ? (
        <Empty>{tab === "all" ? (IOS ? "No inquiries yet. Share your website, or paste a WhatsApp inquiry with the button above." : "No inquiries yet. Share your website, or add a WhatsApp inquiry above.") : "Nothing here."}</Empty>
      ) : (
        <div className="stack">
          {items.map((it) => (
            <div key={it.id} className="panel stack inq-item">
              <div className="row between">
                <div className="stack" style={{ gap: 2 }}>
                  <b>{it.name || it.email || it.phone}</b>
                  <span className="small muted">{[it.phone, it.email].filter(Boolean).join(" · ")}</span>
                </div>
                <div className="row" style={{ gap: 6 }}>
                  <Pill>{it.channel_label}</Pill>
                  <Pill kind={STATUS_KIND[it.status]}>{STATUS[it.status]}</Pill>
                  <span className="small muted">{ago(it.created_at)}</span>
                </div>
              </div>
              {it.message && <p className="inq-msg">{it.message}</p>}
              {(it.attachments || []).length > 0 && (
                <div className="row small">{it.attachments.map((a) => (
                  <a key={a.id} className="btn sm ghost" href={`/api/inquiries/${it.id}/files/${a.id}`}>{a.name} · {Math.max(1, Math.round(a.size / 1024))} KB</a>))}
                </div>
              )}
              {it.channel === "email" && it.verified === false && <span className="small muted">The sender's address couldn't be confirmed — check before you reply.</span>}
              {(it.replies || []).map((r, i) => <div key={i} className="inq-reply small"><b>They replied {ago(r.at)}:</b> {r.text}</div>)}
              {me.features?.lead_brief && <Brief it={it} brief={briefs?.items?.[it.id]} info={briefs} reload={loadBriefs} />}
              <Proposal it={it} reload={reload} />
              {it.quote && <QuoteStatus leadId={it.id} q={it.quote} canMake={canAct(me, "manager") && !!me.features?.quotations} onMade={reload} />}
              <FollowUp it={it} reload={reload} />
              <div className="small">{me.features?.crm && me.features?.pipeline
                ? <Link to={`/pipeline?deal=${it.id}`}>Open the deal</Link>   /* v2.3: the deal (and its contact in the CRM) */
                : <><Link to="/leads">Open in Leads</Link>{me.features?.pipeline ? <> · <Link to="/pipeline">Pipeline</Link></> : null}</>}
                {me.features?.quotations && canAct(me, "manager") ? <> · <Link to={`/quotes?inquiry=${it.id}`}>Make a quotation</Link></> : null}</div>
              {canAct(me, "manager") && <div className="row"><MarkTest it={it} reload={reload} /></div>}
            </div>
          ))}
        </div>
      )}
    </Sheet>
  );
}
