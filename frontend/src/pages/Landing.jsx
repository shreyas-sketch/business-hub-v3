import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, attribution, rememberAttribution, rupees } from "../api.js";
import { Logo } from "../ui.jsx";

const PILLARS = [
  ["01", "Structure", "Your brand message", "AI drafts three one-line messages and a 30-second pitch from what you tell it. You pick and edit."],
  ["02", "Systems", "A website that brings leads", "Your page goes live with an inquiry form. Every inquiry reaches your WhatsApp the moment it comes in."],
  ["03", "Scale", "Posts and replies, written", "A week of social posts, replies to customers and a Business GPT that knows your business."],
];

export default function Landing() {
  const [params] = useSearchParams();
  const [invite, setInvite] = useState(null);
  const [cohort, setCohort] = useState(null);
  const [showcase, setShowcase] = useState([]);
  const [plan, setPlan] = useState(null);

  useEffect(() => {
    rememberAttribution(params);
    const a = attribution();
    if (a.ref) api(`/public/invite/${encodeURIComponent(a.ref)}?src=${encodeURIComponent(a.src || "invite")}`).then((d) => d.valid && setInvite(d)).catch(() => {});
    if (a.c) api(`/public/cohort/${encodeURIComponent(a.c)}`).then((d) => d.valid && setCohort(d)).catch(() => {});
    api("/public/showcase").then(setShowcase).catch(() => {});
    api("/public/plans").then((all) => setPlan(all.find((p) => p.tier === "lite") || null)).catch(() => {});
  }, []);

  return (
    <div className="public">
      <header>
        <div className="mark"><Logo h={44} /><span>Akshat Dani · Chirag J.</span></div>
        <Link className="btn sm ghost" to="/login">Log in</Link>
      </header>

      {invite && (
        <div className="invite-banner">
          <span><b>{invite.business || "A business owner"}</b> invited you to OwnerDesk.{invite.trial_days ? ` Your first ${invite.trial_days} days include Membership features, free.` : ""}</span>
          <Link className="btn sm primary" to="/login">{invite.trial_days ? "Claim it" : "Create your account"}</Link>
        </div>
      )}
      {cohort && !invite && (
        <div className="invite-banner">
          <span>Welcome from <b>{cohort.name || "the Business AI workshop"}</b>. Create your account to get started.</span>
          <Link className="btn sm primary" to="/login">Start now</Link>
        </div>
      )}

      <section className="title-sheet hero" style={{ marginTop: 18 }}>
        <div className="hero-copy">
          <span className="kicker">For business owners</span>
          <h1>Your business website, <em>live</em> in ten minutes.</h1>
          <p className="sub" style={{ fontSize: 17 }}>Tell the AI about your business. It writes your brand message, builds a website with an inquiry form, and sends every new lead to your WhatsApp.</p>
          <div className="row">
            <Link className="btn primary" to="/login">Create your account</Link>
            <a className="btn ghost" href="#showcase">See what owners built</a>
          </div>
          <ul className="hero-points">
            <li>Website at <b>yourname.employz.ai</b></li>
            <li>Every inquiry on your WhatsApp</li>
            <li>Business AI Score out of 100</li>
          </ul>
        </div>
        <HubPreview />
      </section>
      <div className="pillars">
        {PILLARS.map(([n, pillar, title, text]) => (
          <div key={n}>
            <span className="ghost-num">{n}</span>
            <span className="kicker">{pillar}</span>
            <h3>{title}</h3>
            <p className="muted">{text}</p>
          </div>
        ))}
      </div>

      <section style={{ padding: "64px 0 0", display: "grid", gap: 22 }} id="showcase">
        <span className="kicker">Showcase</span>
        <h2>Websites owners put <em>live</em> here.</h2>
        {showcase.length ? (
          <div className="showcase">
            {showcase.map((s) => (
              <a key={s.slug} href={`/s/${s.slug}`} target="_blank" rel="noopener">
                <span className="label">{s.city || "India"}</span>
                <b style={{ fontFamily: "var(--head)", fontWeight: 700, fontSize: 18 }}>{s.name}</b>
                <span className="small muted">{s.headline}</span>
              </a>
            ))}
          </div>
        ) : <p className="muted">The first websites from this week's workshop will appear here.</p>}
      </section>

      {plan && (
        <section style={{ padding: "72px 0 0", display: "grid", gap: 22 }} id="plans">
          <span className="kicker">{plan.name}</span>
          <h2>One plan. <em>Every engine.</em></h2>
          <p className="sub">All 6 engines of your business, with {plan.runs.toLocaleString("en-IN")} AI tokens every month.</p>
          <div className="plan-prices">
            <div className="plan-price">
              <span className="label">Monthly</span>
              <span className="big money">{rupees(plan.price_minor)}<span className="small">/month</span></span>
            </div>
            {plan.price_year_minor ? (
              <div className="plan-price best">
                <span className="label">Yearly</span>
                <span className="big money">{rupees(plan.price_year_minor)}<span className="small">/year</span></span>
              </div>
            ) : null}
          </div>
          <div><Link className="btn primary" to="/login">Create your account</Link></div>
        </section>
      )}
      <footer className="public-foot">
        <span>OwnerDesk, with Akshat Dani and Chirag J.</span>
        <span className="row" style={{ gap: 16 }}><Link to="/data-safety">Is my data safe?</Link><Link to="/login">Log in</Link></span>
      </footer>
    </div>
  );
}

/** A drawing of the hub on the hero, so first-time visitors see what they get before they sign up. Illustrative, not live data. */
function HubPreview() {
  return (
    <div className="hub-preview" aria-hidden="true">
      <div className="hp-bar"><span>Your hub · today</span><i /><i /><i /></div>
      <div className="hp-alert">
        <span className="label" style={{ color: "var(--aqua)" }}>WhatsApp · new inquiry</span>
        <b>Kavita R. wants an L-shape kitchen</b>
        <span className="small muted">2BHK in Baner · asked for a site visit on Saturday</span>
        <span className="hp-reply">Reply drafted — tap to send</span>
      </div>
      <div className="hp-stats">
        <div><span className="label">Website</span><b>Live</b><span className="small muted">yourname.employz.ai</span></div>
        <div><span className="label">Leads this week</span><b>6</b><span className="small muted">2 waiting for you</span></div>
      </div>
      <div className="hp-score">
        <b>82</b><span className="muted">/100</span>
        <div><span className="label">Business AI Score</span><div className="hp-meter"><i style={{ width: "82%" }} /></div></div>
      </div>
      <div className="hp-posts">
        <span className="label">This week's posts</span>
        <div>{["Mon", "Wed", "Fri"].map((d, i) => <span key={d} className={i < 2 ? "done" : ""}>{d}</span>)}</div>
      </div>
    </div>
  );
}
