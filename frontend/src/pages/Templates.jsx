import React from "react";
import { api, ago } from "../api.js";
import { Sheet, useHub, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill } from "../v2.jsx";
import { FeatureStates, IndustryPicker } from "../templates.jsx";
import { IndustryCard } from "../components/EventCards.jsx";

/** The coach, their notes and what was changed in this hub: the owner's "Your coach" page, and the bottom of the templates page. */
function CoachAndChanges({ d }) {
  return (
    <div className="grid2" style={{ alignItems: "start" }}>
      <div className="panel">
        <span className="label">Your coach</span>
        {d.coaches.length ? d.coaches.map((c) => <p key={c.phone} className="small"><b>{c.name}</b></p>)
          : <p className="small muted">No coach is linked to this account yet. The OwnerDesk team looks after the setup.</p>}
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
  );
}

/**
 * v2.5: /templates.
 * - The owner and their managers: "Your coach" — their coach, the coach's notes and every change made in their hub, with a small
 *   read-only sample for their industry. The templates themselves are never shown to them.
 * - A coach or the OwnerDesk team looking at the hub: pick the client's industry and see every template's state.
 */
export default function Templates() {
  const { me, toast, refresh } = useHub();
  const [d, reload] = useLoad("/templates");
  if (!d) return <Sheet kicker="Setup" id="T-01" title="Loading…"><Loading /></Sheet>;
  if (!d.templates) {
    return (
      <Sheet kicker="Setup · Your coach" id="T-01" title={<>Your coach and what <em>changed</em>.</>}
        sub="Your coach and the OwnerDesk team help set up your hub. Every change they make is listed here, and you can change anything back.">
        <IndustryCard />
        <CoachAndChanges d={d} />
        {!me.workspace.is_team && <div className="panel">
          <span className="label">Your sign-up answers</span>
          <p className="small muted">The 15 questions about your business. Your coach uses them to prepare your blueprint.</p>
          <a className="btn sm" href="/signup-form">{me.signup_form?.done ? "Look at or change my answers" : "Answer the 15 questions"}</a>
        </div>}
      </Sheet>
    );
  }
  const ind = d.industries.find((i) => i.key === d.pick.industry);
  const model = d.models.find((m) => m.key === (d.pick.model || ind?.model));
  const title = !d.pick.industry ? <>Pick their <em>industry</em>.</> : <>{d.available} templates ready for <em>{ind?.label}</em>.</>;
  const save = async (body) => {
    const r = await api("/templates/industry", { method: "PUT", body });
    toast(r.results?.length ? "Saved. Their templates are being switched to the new industry." : "Saved"); reload(); refresh();
  };
  return (
    <Sheet kicker="Setup · Industry templates" id="T-01" title={title}
      sub="Ready-made content for their website, brand kit, SOPs, pipeline, quotations and more, written for their industry. Each template fills only what's empty, and can be undone. The owner never sees the templates, only the result.">
      <div className="panel">
        <span className="label">Their industry</span>
        {d.pick.industry && <p className="small">{ind?.label} · {model?.label}.</p>}
        <IndustryPicker data={d} onSave={save} saveLabel={d.pick.industry ? "Save the change" : "Save the industry"}
          changeNote={d.used ? "Saving a new industry switches every template: the old ones are taken out (anything edited by hand stays), the new ones go in, and SOPs nobody has edited are rewritten." : undefined} />
      </div>

      {d.pick.industry && (
        <div className="stack">
          <div className="row between"><span className="label">The templates</span><span className="small muted">{d.used} used · {d.available} ready</span></div>
          <p className="small muted">Open a page to preview its template and use it. Templates marked “Needs …” are for features their plan doesn't have yet: put them in now and they're ready the day they upgrade.</p>
          <FeatureStates features={d.features} onChanged={reload} />
        </div>
      )}

      <CoachAndChanges d={d} />
      {me.viewing && <p className="small muted">You're looking at this page as {me.viewing.as === "coach" ? "their coach" : "the OwnerDesk team"}.</p>}
    </Sheet>
  );
}
