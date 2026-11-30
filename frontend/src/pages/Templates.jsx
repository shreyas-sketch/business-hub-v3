import React from "react";
import { api, ago, day } from "../api.js";
import { Sheet, useHub, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill } from "../v2.jsx";
import { FeatureStates, IndustryPicker } from "../templates.jsx";

/** v2.5: the owner's Industry templates page — pick the industry, see what's open, the coach and their notes, what changed. */
export default function Templates() {
  const { me, toast, refresh } = useHub();
  const [d, reload] = useLoad("/templates");
  if (!d) return <Sheet kicker="Setup · Industry templates" id="T-01" title={<>Ready-made for your <em>industry</em>.</>}><Loading /></Sheet>;
  const ind = d.industries.find((i) => i.key === d.pick.industry);
  const model = d.models.find((m) => m.key === (d.pick.model || ind?.model));
  const title = !d.pick.industry ? <>Pick your <em>industry</em>.</> : d.pick.unlocked ? <>{d.available} templates ready for <em>{ind?.label}</em>.</>
    : <>Waiting for your coach's <em>go-ahead</em>.</>;
  const save = async (body) => {
    if (d.pick.industry && d.pick.industry !== body.industry && !window.confirm("Change your industry? The templates close until the go-ahead for the new one.")) return;
    await api("/templates/industry", { method: "PUT", body });
    toast("Saved"); reload(); refresh();
  };
  return (
    <Sheet kicker="Setup · Industry templates" id="T-01" title={title}
      sub="Ready-made content for your website, brand kit, SOPs, pipeline, quotations and more, written for your industry. Each template fills only what's empty, and you can undo it.">
      <div className="panel">
        <span className="label">Your industry</span>
        {d.pick.industry && (
          <p className="small">{ind?.label} · {model?.label}.{" "}
            {d.pick.unlocked ? <>Opened by {d.pick.unlocked_by || "your coach"}{d.pick.unlocked_at ? ` on ${day(d.pick.unlocked_at)}` : ""}.</>
              : <>Your coach{d.coaches.length ? "" : " (or the OwnerDesk team)"} opens the templates from their side. You'll get a notice when they're open.</>}
          </p>
        )}
        {d.can_pick ? <IndustryPicker data={d} onSave={save} saveLabel={d.pick.industry ? "Save the change" : "Save my industry"} />
          : <p className="small muted">Ask the business owner or a manager to pick the industry.</p>}
      </div>

      {d.pick.industry && (
        <div className="stack">
          <div className="row between"><span className="label">The templates</span><span className="small muted">{d.used} used · {d.available} ready</span></div>
          <p className="small muted">Open a page to preview its template and use it. Templates marked “Upgrade to use” are part of a higher plan.</p>
          <FeatureStates features={d.features} />
        </div>
      )}

      <div className="grid2" style={{ alignItems: "start" }}>
        <div className="panel">
          <span className="label">Your coach</span>
          {d.coaches.length ? d.coaches.map((c) => <p key={c.phone} className="small"><b>{c.name}</b></p>)
            : <p className="small muted">No coach is linked to your account. The OwnerDesk team gives the go-ahead for your templates.</p>}
          {d.notes.length > 0 && <span className="label">Notes for you</span>}
          {d.notes.map((n, i) => (
            <div key={i} className="tp-row"><p className="small" style={{ margin: 0, whiteSpace: "pre-wrap" }}>{n.text}</p><span className="small muted">{n.by} · {ago(n.at)}</span></div>
          ))}
        </div>
        <div className="panel">
          <span className="label">Changed by your coach or the OwnerDesk team</span>
          {!d.changes.length ? <Empty>Nothing yet. When your coach changes something in your hub, it shows here.</Empty> : d.changes.map((c, i) => (
            <div key={i} className="tp-row">
              <p className="small" style={{ margin: 0 }}>{c.what}</p>
              <span className="small muted">{c.by} · <Pill>{c.level === "coach" ? "Coach" : "OwnerDesk team"}</Pill> · {ago(c.at)}</span>
            </div>
          ))}
        </div>
      </div>
      {me.viewing && <p className="small muted">You're looking at this page as {me.viewing.as === "coach" ? "their coach" : "the OwnerDesk team"}.</p>}
    </Sheet>
  );
}
