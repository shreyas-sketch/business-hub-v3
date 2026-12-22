import React, { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api, rupees, setChangedHandler, setLimitHandler, setLockedHandler, localPhone, tokenSpan } from "./api.js";
import { Copy, Gate, HubCtx, LockIcon, Logo, Modal } from "./ui.jsx";
import { Finder, Icon, allPages, findPage, rememberPage } from "./shell.jsx";
import { TemplateSlot, ViewBanner } from "./templates.jsx";
import Landing from "./pages/Landing.jsx";
import Login from "./pages/Login.jsx";
import Onboarding from "./pages/Onboarding.jsx";
import Home from "./pages/Home.jsx";
const ResetPassword = lazy(() => import("./pages/ResetPassword.jsx"));
const Brand = lazy(() => import("./pages/Brand.jsx"));
const Website = lazy(() => import("./pages/Website.jsx"));
const Leads = lazy(() => import("./pages/Leads.jsx"));
const Writer = lazy(() => import("./pages/Writer.jsx"));
const Outputs = lazy(() => import("./pages/Outputs.jsx"));
const Invite = lazy(() => import("./pages/Invite.jsx"));
const Plans = lazy(() => import("./pages/Plans.jsx"));
const Admin = lazy(() => import("./pages/Admin.jsx"));
const AdminFeatures = lazy(() => import("./pages/AdminFeatures.jsx"));
const AdminReports = lazy(() => import("./pages/AdminReports.jsx"));
const AdminOwner = lazy(() => import("./pages/AdminOwner.jsx"));
const AdminCalls = lazy(() => import("./pages/AdminCalls.jsx"));
const Goals = lazy(() => import("./pages/Goals.jsx"));
const Insights = lazy(() => import("./pages/Insights.jsx"));
const Team = lazy(() => import("./pages/Team.jsx"));
const Tasks = lazy(() => import("./pages/Tasks.jsx"));
const Meetings = lazy(() => import("./pages/Meetings.jsx"));
const Approvals = lazy(() => import("./pages/Approvals.jsx"));
const Agents = lazy(() => import("./pages/Agents.jsx"));
const Office = lazy(() => import("./pages/Office.jsx"));
const Money = lazy(() => import("./pages/Money.jsx"));
const Recordings = lazy(() => import("./pages/Recordings.jsx"));
const AdminRecordings = lazy(() => import("./pages/AdminRecordings.jsx"));
const Score = lazy(() => import("./pages/Score.jsx"));
const LaunchKit = lazy(() => import("./pages/LaunchKit.jsx"));
const Week = lazy(() => import("./pages/Week.jsx"));
const Calendar = lazy(() => import("./pages/Calendar.jsx"));
const MemberCall = lazy(() => import("./pages/MemberCall.jsx"));
const Board = lazy(() => import("./pages/Board.jsx"));
const Tools = lazy(() => import("./pages/Tools.jsx"));
const Magic = lazy(() => import("./pages/Magic.jsx"));
const Gaps = lazy(() => import("./pages/Gaps.jsx"));
const LeadMagnet = lazy(() => import("./pages/LeadMagnet.jsx"));
const Offers = lazy(() => import("./pages/Offers.jsx"));
const Levers = lazy(() => import("./pages/Levers.jsx"));
const Portfolio = lazy(() => import("./pages/Portfolio.jsx"));
const Pipeline = lazy(() => import("./pages/Pipeline.jsx"));
const Leaks = lazy(() => import("./pages/Leaks.jsx"));
const EndGoals = lazy(() => import("./pages/EndGoals.jsx"));
const Crm = lazy(() => import("./pages/Crm.jsx"));
const Customers = lazy(() => import("./pages/Customers.jsx"));
const Quotes = lazy(() => import("./pages/Quotes.jsx"));
const Setup = lazy(() => import("./pages/Setup.jsx"));
const SignupForm = lazy(() => import("./pages/SignupForm.jsx"));
const Dashboard = lazy(() => import("./pages/Dashboard.jsx"));
const Knowledge = lazy(() => import("./pages/Knowledge.jsx"));
const Compliance = lazy(() => import("./pages/Compliance.jsx"));
const CashFlow = lazy(() => import("./pages/CashFlow.jsx"));
const BrandKit = lazy(() => import("./pages/BrandKit.jsx"));
const AdminCompliance = lazy(() => import("./pages/AdminCompliance.jsx"));
const AdminEmail = lazy(() => import("./pages/AdminEmail.jsx"));
const Inquiries = lazy(() => import("./pages/Inquiries.jsx"));
const Staff = lazy(() => import("./pages/Staff.jsx"));
const Chats = lazy(() => import("./pages/Chats.jsx"));
const Connections = lazy(() => import("./pages/Connections.jsx"));
const CompanyBrain = lazy(() => import("./pages/CompanyBrain.jsx"));
const Campaigns = lazy(() => import("./pages/Campaigns.jsx"));
const Gym = lazy(() => import("./pages/Gym.jsx"));
const Results = lazy(() => import("./pages/Results.jsx"));
const Workforce = lazy(() => import("./pages/Workforce.jsx"));
const Day1 = lazy(() => import("./pages/Day1.jsx"));
const Event = lazy(() => import("./pages/Event.jsx"));
const AdminEvent = lazy(() => import("./pages/AdminEvent.jsx"));
const AdminDay1 = lazy(() => import("./pages/AdminDay1.jsx"));
const Expenses = lazy(() => import("./pages/Expenses.jsx"));
const BankStatement = lazy(() => import("./pages/BankStatement.jsx"));
const Gst = lazy(() => import("./pages/Gst.jsx"));
const CustomerRisk = lazy(() => import("./pages/CustomerRisk.jsx"));
const GettingPaid = lazy(() => import("./pages/GettingPaid.jsx"));
const Competitors = lazy(() => import("./pages/Competitors.jsx"));
const Research = lazy(() => import("./pages/Research.jsx"));
const Reputation = lazy(() => import("./pages/Reputation.jsx"));
const WinBack = lazy(() => import("./pages/WinBack.jsx"));
const LeadResponse = lazy(() => import("./pages/LeadResponse.jsx"));
// v2.3 (OwnerDesk)
const Audit = lazy(() => import("./pages/Audit.jsx"));
const AdminAudit = lazy(() => import("./pages/AdminAudit.jsx"));
const Contacts = lazy(() => import("./pages/Contacts.jsx"));
const LeadIdeas = lazy(() => import("./pages/LeadIdeas.jsx"));
const Social = lazy(() => import("./pages/Social.jsx"));
const KeyPerson = lazy(() => import("./pages/KeyPerson.jsx"));
const KeyPersonForm = lazy(() => import("./pages/KeyPersonForm.jsx"));
const Tenders = lazy(() => import("./pages/Tenders.jsx"));
const Engine = lazy(() => import("./pages/Engine.jsx"));
const AdminOnboarding = lazy(() => import("./pages/AdminOnboarding.jsx"));
// v2.4: the growth features
const Prospects = lazy(() => import("./pages/Prospects.jsx"));
const CallCoach = lazy(() => import("./pages/CallCoach.jsx"));
const AiTeam = lazy(() => import("./pages/AiTeam.jsx"));
// v2.5: industry templates, coaches, super admin
const Templates = lazy(() => import("./pages/Templates.jsx"));
const CoachClients = lazy(() => import("./pages/Coach.jsx").then((m) => ({ default: m.CoachClients })));
const CoachClient = lazy(() => import("./pages/Coach.jsx").then((m) => ({ default: m.CoachClient })));
const AdminCoaches = lazy(() => import("./pages/AdminCoaches.jsx"));
const AdminTemplates = lazy(() => import("./pages/AdminTemplates.jsx"));
const AdminTemplateIndustry = lazy(() => import("./pages/AdminTemplates.jsx").then((m) => ({ default: m.AdminTemplateIndustry })));
const kit = (name) => lazy(() => import("./pages/Kits.jsx").then((m) => ({ default: m[name] })));
const [Competence, Culture, Decisions, Hiring, Reviews, Roles, Sops] = ["Competence", "Culture", "Decisions", "Hiring", "Reviews", "Roles", "Sops"].map(kit);

/* Every page: [path, component, the feature that unlocks it (null = every plan), lowest role that may open it].
   The menu itself comes from the server (me.menu), so the admin's order, names and switches show at once. */
const PAGES = [
  ["/home", Home, null, "staff"], ["/recordings", Recordings, "recordings", "staff"], ["/recordings/:id", Recordings, "recordings", "staff"],
  ["/brand", Brand, "brand_message", "owner"], ["/score", Score, "business_score", "owner"], ["/website", Website, "website", "owner"],
  ["/leads", Leads, "leads", "staff"], ["/writer", Writer, "ai_writer", "staff"], ["/outputs", Outputs, "outputs", "staff"],
  ["/launch-kit", LaunchKit, "launch_kit", "owner"], ["/invite", Invite, "invite", "owner"], ["/plans", Plans, null, "owner"],
  ["/week", Week, "week", "manager"], ["/calendar", Calendar, "content_calendar", "staff"], ["/member-call", MemberCall, "member_call", "owner"],
  ["/board", Board, "cohort_board", "owner"], ["/tools", Tools, "ai_tools", "staff"], ["/sops", Sops, "sop_library", "staff"],
  ["/magic", Magic, "magic_number", "manager"], ["/gaps", Gaps, "gaps_scan", "owner"], ["/insights", Insights, "funnel", "manager"],
  ["/approvals", Approvals, "approvals", "manager"], ["/agents", Agents, "automations", "manager"], ["/lead-magnet", LeadMagnet, "lead_magnet", "owner"],
  ["/offers", Offers, "offer_ladder", "owner"], ["/goals", Goals, "goals", "manager"], ["/levers", Levers, "revenue_levers", "manager"],
  ["/portfolio", Portfolio, "customer_portfolio", "manager"], ["/pipeline", Pipeline, "pipeline", "staff"], ["/leaks", Leaks, "funnel_leaks", "manager"],
  ["/end-goals", EndGoals, "end_goals", "owner"], ["/decisions", Decisions, "decision_log", "owner"], ["/hiring", Hiring, "hiring", "manager"],
  ["/crm", Crm, "crm_sync", "owner"], ["/customers", Customers, "customers", "manager"], ["/money", Money, "money_owed", "manager"],
  ["/quotes", Quotes, "quotations", "manager"], ["/setup", Setup, "setup_tracker", "owner"], ["/dashboard", Dashboard, "smart_dashboard", "manager"],
  ["/knowledge", Knowledge, "business_brain", "owner"], ["/compliance", Compliance, "compliance_calendar", "manager"], ["/cash-flow", CashFlow, "cash_flow", "manager"],
  ["/brand-kit", BrandKit, "brand_kit", "owner"], ["/inquiries", Inquiries, "inquiry_desk", "staff"], ["/inquiries/new", Inquiries, "inquiry_desk", "staff"],
  ["/staff", Staff, "ai_staff", "manager"], ["/chats", Chats, "whatsapp_ai", "staff"], ["/connections", Connections, "connections", "owner"],
  ["/company-brain", CompanyBrain, "company_brain", "manager"], ["/campaigns", Campaigns, "campaigns", "manager"], ["/gym", Gym, "training_gym", "staff"],
  ["/results", Results, "results_report", "owner"], ["/team", Team, "team_logins", "owner"], ["/roles", Roles, "role_clarity", "staff"],
  ["/culture", Culture, "culture_plan", "staff"], ["/competence", Competence, "competence_plan", "staff"], ["/meetings", Meetings, "meetings", "staff"],
  ["/tasks", Tasks, "tasks", "staff"], ["/reviews", Reviews, "monthly_review", "manager"], ["/workforce", Workforce, "workforce", "owner"],
  ["/office", Office, "agentic_office", "manager"],
  ["/expenses", Expenses, "expenses", "staff"], ["/bank-statement", BankStatement, "bank_reader", "owner"], ["/gst", Gst, "gst_setaside", "manager"],
  ["/customer-risk", CustomerRisk, "customer_risk", "manager"], ["/getting-paid", GettingPaid, "getting_paid", "manager"],
  ["/competitors", Competitors, "competitor_watch", "manager"], ["/research", Research, "market_research", "manager"],
  ["/reputation", Reputation, "reputation", "manager"], ["/win-back", WinBack, "win_back", "manager"], ["/lead-response", LeadResponse, "lead_response", "manager"],
  // v2.3 (OwnerDesk)
  ["/audit", Audit, "engine_audit", "owner"], ["/contacts", Contacts, "crm", "staff"], ["/contacts/:id", Contacts, "crm", "staff"],
  ["/lead-ideas", LeadIdeas, "lead_ideas", "manager"], ["/social", Social, "social_media", "staff"], ["/key-person", KeyPerson, "key_person", "owner"],
  ["/tenders", Tenders, "tender_finder", "manager"],
  ["/engine/:key", Engine, null, "staff"],
  // v2.4: the growth features
  ["/prospects", Prospects, "prospects", "manager"], ["/prospects/:id", Prospects, "prospects", "manager"],
  ["/call-coach", CallCoach, "call_coach", "manager"], ["/ai-team", AiTeam, "ai_team", "manager"],
  // v2.5: industry templates (the owner or a manager; a coach looking at the hub)
  ["/templates", Templates, null, "manager"],
];

const NAV_KEY = "ah_nav_open";
const readNav = () => { try { return JSON.parse(localStorage.getItem(NAV_KEY) || "{}"); } catch { return {}; } };

/** The menu: groups fold, usable pages first, locked ones tucked under "N more", and the current page's group always open. */
function Nav({ me, pathname }) {
  const [saved, setSaved] = useState(readNav);
  const toggle = (key, value) => setSaved((cur) => {
    const next = { ...cur, [key]: value };
    try { localStorage.setItem(NAV_KEY, JSON.stringify(next)); } catch { /* private mode: just this visit */ }
    return next;
  });
  const isOn = (path) => (path === "/admin" ? pathname === "/admin" : pathname === path || pathname.startsWith(path + "/"));
  const admin = me.user.role === "admin" ? [{ group: "Admin", items: [
    { key: "a-pulse", label: "Pulse", path: "/admin" }, { key: "a-reports", label: "Reports", path: "/admin/reports" },
    { key: "a-features", label: "Features & plans", path: "/admin/features" },
    { key: "a-event", label: "Live event", path: "/admin/event" }, { key: "a-day1", label: "Day-1 reports", path: "/admin/day1" },
    { key: "a-calls", label: "Manage member calls", path: "/admin/calls" }, { key: "a-rec", label: "Manage recordings", path: "/admin/recordings" },
    { key: "a-compliance", label: "Compliance rules", path: "/admin/compliance" }, { key: "a-email", label: "Email", path: "/admin/email" },
    { key: "a-onboarding", label: "Onboarding", path: "/admin/onboarding" }, { key: "a-audit", label: "Engine Audit", path: "/admin/audit" }] }] : [];
  // v2.5: coaches, the template library and owners' hubs (admins); a coach's own login has only their clients
  const staff = me.user.role === "coach" ? [{ group: "Coach", items: [{ key: "c-clients", label: "My clients", path: "/coach" }] }]
    : me.user.role === "admin" ? [{ group: "Coaches & templates", items: [
      { key: "a-hubs", label: "Owners' hubs", path: "/coach" }, { key: "a-coaches", label: "Coaches", path: "/admin/coaches" },
      { key: "a-templates", label: "Industry templates", path: "/admin/templates" }] }, ...admin] : [];
  // v2.5: a coach or admin looking at a client's hub picks the industry and uses its templates; the owner and their managers see
  // only "Your coach" (the coach, their notes and what was changed) — never the templates
  const ready = me.viewing ? [{ group: "Ready-made", items: [{ key: "templates", label: "Industry templates", path: "/templates" }] }]
    : me.user.role !== "coach" && me.user.role !== "admin" && ["owner", "manager"].includes(me.workspace.role)
      ? [{ group: "Your coach", items: [{ key: "templates", label: "Your coach", path: "/templates" }] }] : [];
  // v2.3: each engine's own page comes first in its group; an engine that opens on a later event day says so
  const groups = [...staff, ...ready, ...(me.user.role === "coach" ? [] : me.menu || []).map((g) => (g.engine
    ? { ...g, items: [{ key: `engine-${g.section}`, label: `About the ${g.group}`, path: `/engine/${g.section}` }, ...g.items] } : g))];
  const shut = (g) => (g.engine ? (me.engines || []).find((x) => x.key === g.section && !x.open) : null);
  const usable = groups.reduce((n, g) => n + g.items.filter((it) => !it.locked).length, 0);
  const crowded = usable > 24; // with most of the menu unlocked, start with only the current group and Start open

  return (
    <nav className="nav" aria-label="Main">
      {groups.map((g, gi) => {
        const { group, items, section } = g;
        const later = shut(g);
        const open_ = items.filter((it) => !it.locked);
        const locked = items.filter((it) => it.locked);
        const here = items.some((it) => isOn(it.path));
        const byDefault = gi < staff.length || (crowded ? here || group === "Start" : open_.length > 0 || here);
        const expanded = here || (saved[group] ?? byDefault);
        const showLocked = saved[`${group}:locked`] ?? false;
        const link = (it) => (
          <NavLink key={it.key} to={it.path} end={it.path === "/admin"} className={({ isActive }) => `${isActive ? "on" : ""} ${it.locked ? "locked" : ""}`}>
            <span>{it.label}{it.sub && <small className="nav-sub">{it.sub}</small>}</span>
            {it.locked && it.lock === "day" ? <span className="tier" title={`Opens on Day ${it.opens_day} of the event`}><LockIcon />Day {it.opens_day}</span>
              : it.locked ? <span className="nav-lock" role="img" aria-label="Locked"
                  title={me.ui?.menu === "engines" ? "Part of OwnerDesk Membership" : `Unlocks with ${it.tier_name}`}><LockIcon /></span>
              : it.path === "/approvals" && me.approvals_waiting ? <span className="count" aria-label={`${me.approvals_waiting} waiting`}>{me.approvals_waiting}</span>
              : it.path === "/tasks" && me.my_open_tasks ? <span className="count" aria-label={`${me.my_open_tasks} open`}>{me.my_open_tasks}</span>
              : it.path === "/leads" && me.progress.first_lead ? <span className="dot" aria-hidden="true" /> : null}
          </NavLink>
        );
        return (
          <div key={group} className={`nav-group ${expanded ? "open" : ""}`}>
            <button type="button" className="group" aria-expanded={expanded} onClick={() => !here && toggle(group, !expanded)} disabled={here}>
              <span><Icon name={group} />{group}</span>
              <span className="meta">{later ? <span className="tier" title={`Opens on Day ${g.day} of the event`}>Day {g.day}</span>
                : !expanded && <span className="n">{open_.length || items.length}</span>}{!here && <i className="chev" aria-hidden="true" />}</span>
            </button>
            {expanded && (
              <div className="items">
                {open_.map(link)}
                {locked.length > 0 && (open_.length === 0 || showLocked || locked.some((it) => isOn(it.path))
                  ? <>{locked.map(link)}{open_.length > 0 && <button type="button" className="more" onClick={() => toggle(`${group}:locked`, false)}>Hide locked</button>}</>
                  : <button type="button" className="more" onClick={() => toggle(`${group}:locked`, true)} title="Pages that unlock on a bigger plan"><LockIcon />Show {locked.length} locked</button>)}
                {section === "account" && me.links?.community_link && (
                  <a href={me.links.community_link} target="_blank" rel="noopener noreferrer"><span>WhatsApp community</span><span className="muted">↗</span></a>)}
                {section === "account" && me.links?.support_email && (
                  <a href={`mailto:${me.links.support_email}`}><span>Email support</span><span className="muted">↗</span></a>)}
              </div>
            )}
            {gi === staff.length - 1 && staff.length > 0 && <hr className="nav-rule" />}
          </div>
        );
      })}
    </nav>
  );
}

function Shell({ me, children }) {
  const [open, setOpen] = useState(false);
  const [finding, setFinding] = useState(false);
  const [account, setAccount] = useState(false);
  const loc = useLocation();
  const pages = allPages(me);
  const here = findPage(pages, loc.pathname);
  useEffect(() => { setOpen(false); setAccount(false); if (here && !here.locked) rememberPage(here.path); }, [loc.pathname]);  // eslint-disable-line react-hooks/exhaustive-deps
  // keep the current page visible in a long menu
  useEffect(() => { document.querySelector(".nav a.on")?.scrollIntoView({ block: "nearest" }); }, [loc.pathname]);
  // "/" or Ctrl/⌘ K opens Go to, unless someone is typing
  useEffect(() => {
    const k = (e) => {
      const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !typing)) { e.preventDefault(); setFinding(true); }
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);
  // the account menu closes on a click anywhere else, or Esc
  useEffect(() => {
    if (!account) return undefined;
    const click = (e) => { if (!e.target.closest(".me-menu, .me-btn")) setAccount(false); };
    const esc = (e) => { if (e.key === "Escape") setAccount(false); };
    document.addEventListener("mousedown", click); window.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", click); window.removeEventListener("keydown", esc); };
  }, [account]);
  const logout = async () => { await api("/auth/logout", { method: "POST" }); window.location.href = "/"; };
  // v2.5: a coach's own login, and a coach or the team looking at a client's hub, say so
  const who = me.viewing ? `${me.viewing.as === "coach" ? "Coach" : "OwnerDesk team"} view`
    : me.user.role === "coach" ? `${me.user.name || "Coach"} · coach`
    : me.workspace.is_team ? `${me.user.name || "Team"} · ${me.workspace.role}`
    : me.event ? `Event access${me.event.day ? ` · Day ${me.event.day}` : ""}` : me.user.plan_name;
  const name = me.user.role === "coach" ? "OwnerDesk coach" : me.business_name || "Your business";
  const initials = (me.user.name || name).trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "AH";
  const runsPct = Math.min(100, (me.runs.left / Math.max(me.runs.allowance + me.runs.bonus, 1)) * 100);
  const can = (key) => pages.some((p) => p.key === key && !p.locked);
  const leadsTab = can("inquiry_desk") ? ["/inquiries", "Inquiries"] : ["/leads", "Leads"];
  const isOn = (path) => loc.pathname === path || loc.pathname.startsWith(path + "/");
  return (
    <div className="shell">
      <div className="topbar">
        <div className="mark mark-row"><Logo h={34} /><span>{me.business_name || ""}</span></div>
        <button className="btn sm ghost" onClick={() => setOpen(true)}>Menu</button>
      </div>
      <aside className={`rail ${open ? "open" : ""}`} aria-label="Menu">
        <div className="row between" style={{ flexWrap: "nowrap" }}>
          <div className="mark"><Logo h={42} /><b title={name}>{name}</b><span className="plan-chip">{who}</span></div>
          {open && <button className="btn sm ghost" onClick={() => setOpen(false)}>Close</button>}
        </div>
        <button type="button" className="find-btn" onClick={() => { setOpen(false); setFinding(true); }}><Icon name="search" />Go to…<kbd>/</kbd></button>
        <Nav me={me} pathname={loc.pathname} />
        <div className="foot">
          {me.user.role !== "coach" && <div className="runs">
            <span>{me.event ? "AI tokens for the event" : "AI tokens this month"}</span><b>{me.runs.left.toLocaleString("en-IN")} left</b>
            <div className="meter ai-meter" role="meter" aria-label="AI tokens left" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(runsPct)}><i style={{ width: `${runsPct}%` }} /></div>
          </div>}
          <button type="button" className="logout" onClick={logout}><Icon name="logout" />Log out</button>
        </div>
      </aside>
      <main className="main">
        <header className="appbar">
          <nav className="crumbs" aria-label="You are here">
            {here ? <><span>{here.group}</span><span className="sep" aria-hidden="true">/</span><b>{here.label}</b></> : <b>{name}</b>}
          </nav>
          <button type="button" className="find" onClick={() => setFinding(true)}><Icon name="search" />Go to a page<kbd>/</kbd></button>
          {me.approvals_waiting > 0 && (
            <NavLink to="/approvals" className="waiting" title="Messages waiting for you to send"><b>{me.approvals_waiting}</b>Send list</NavLink>
          )}
          <button type="button" className="me-btn" aria-haspopup="true" aria-expanded={account} aria-label="Your account" onClick={() => setAccount((a) => !a)}>{initials}</button>
          {account && (
            <div className="me-menu" role="menu">
              <div className="who"><b>{me.user.name || name}</b><span className="small muted">{me.user.plan_name}{me.workspace.is_team ? ` · ${me.workspace.role}` : ""}</span></div>
              <div className="stack" style={{ gap: 6 }}>
                <span className="small muted">AI tokens {tokenSpan(me)}: {me.runs.left} left</span>
                <div className="meter ai-meter"><i style={{ width: `${runsPct}%` }} /></div>
              </div>
              <div>
                {me.workspace.role === "owner" && !me.viewing && <NavLink to="/plans" role="menuitem">Plans & billing</NavLink>}
                {can("business_brain") && <NavLink to="/knowledge" role="menuitem">Knowledge Hub</NavLink>}
                <button type="button" className="linkish" role="menuitem" onClick={logout}>Log out</button>
              </div>
            </div>
          )}
        </header>
        <div className="desk"><ViewBanner />{children}</div>
      </main>
      <nav className="tabbar" aria-label="Shortcuts">
        <NavLink to={me.landing || "/home"} className={isOn(me.landing || "/home") ? "on" : ""}><Icon name="Start" />Home</NavLink>
        <NavLink to={leadsTab[0]} className={isOn(leadsTab[0]) ? "on" : ""}><Icon name="inbox" />{leadsTab[1]}</NavLink>
        {can("approvals")
          ? <NavLink to="/approvals" className={isOn("/approvals") ? "on" : ""}><Icon name="send" />Send list{me.approvals_waiting > 0 && <span className="badge">{me.approvals_waiting}</span>}</NavLink>
          : <NavLink to="/website" className={isOn("/website") ? "on" : ""}><Icon name="Systems" />Website</NavLink>}
        <button type="button" onClick={() => setFinding(true)}><Icon name="search" />Go to</button>
      </nav>
      {finding && <Finder me={me} onClose={() => setFinding(false)} />}
    </div>
  );
}

function LimitModal({ detail, me, onClose, upgrade }) {
  if (me.ui?.menu === "engines") {   // v2.3: tokens, one paid plan, no invite rewards
    return (
      <Modal onClose={onClose}>
        <span className="kicker">AI tokens</span>
        <h2>You've used your <em>AI tokens</em>.</h2>
        <p className="sub">{me.event ? "That's every token for the event." : "Your tokens refill on the 1st of next month."}{" "}
          Everything you've made is saved, and pages that don't use AI keep working.</p>
        {!me.paid && (
          <div className="panel">
            <span className="label">{me.membership?.name || "OwnerDesk Membership"}</span>
            <p>{me.membership?.runs} AI tokens every month, and every engine open. <span className="money">{rupees(me.membership?.price_minor)}/month</span>
              {me.membership?.price_year_minor ? <> or <span className="money">{rupees(me.membership.price_year_minor)}/year</span></> : null}.</p>
            <button className="btn money" onClick={() => { onClose(); upgrade("lite", "runs"); }}>How to join</button>
          </div>
        )}
        {me.paid && me.links?.support_email && <p className="small muted">Need more this month? Email <a href={`mailto:${me.links.support_email}`}>{me.links.support_email}</a>.</p>}
        <button className="btn ghost" onClick={onClose}>Close</button>
      </Modal>
    );
  }
  return (
    <Modal onClose={onClose}>
      <span className="kicker">AI tokens</span>
      <h2>You've used this month's <em>runs</em>.</h2>
      <p className="sub">Two ways to keep going. Your runs refill on the 1st of next month either way.</p>
      <div className="panel">
        <span className="label">Invite another business owner</span>
        <p>{detail.invite.reward}. They start with a month of Membership features.</p>
        <div className="row"><input className="input mono" readOnly value={detail.invite.link} style={{ flex: 1, minWidth: 200 }} /><Copy text={detail.invite.link} /></div>
      </div>
      <div className="panel">
        <span className="label">Or upgrade</span>
        <p>{detail.upgrade.name}: <span className="money">{rupees(detail.upgrade.price_minor)}/{detail.upgrade.period}</span> — {detail.upgrade.runs} runs a month, your weekly plan, the content calendar and ready-made AI tools.</p>
        <button className="btn money" onClick={() => { onClose(); upgrade("lite", "runs"); }}>See Membership</button>
      </div>
      <button className="btn ghost" onClick={onClose}>Not now</button>
    </Modal>
  );
}

export default function App() {
  const [me, setMe] = useState(undefined);
  const [limit, setLimit] = useState(null);
  const [toastMsg, setToast] = useState(null);
  const [contact, setContact] = useState(null);
  const [locked, setLocked] = useState(null);
  const nav = useNavigate();
  const loc = useLocation();

  const refresh = useCallback(() => api("/me").then(setMe).catch(() => setMe(null)), []);
  useEffect(() => { refresh(); }, [refresh, loc.pathname]);
  useEffect(() => { setLimitHandler((d) => setLimit(d)); setLockedHandler((d) => setLocked(d)); }, []);
  // AI tokens left: re-read shortly after anything that may have spent one (or got one back), without re-rendering the
  // whole hub when the count didn't move
  const refreshRuns = useCallback(() => api("/me").then((m) => setMe((cur) => (
    cur && m && JSON.stringify(cur.runs) !== JSON.stringify(m.runs) ? { ...cur, runs: m.runs } : cur))).catch(() => {}), []);
  useEffect(() => {
    let t;
    setChangedHandler(() => { clearTimeout(t); t = setTimeout(refreshRuns, 800); });
    return () => { clearTimeout(t); setChangedHandler(() => {}); };
  }, [refreshRuns]);
  const toast = useCallback((msg, kind = "ok") => { setToast({ msg, kind }); setTimeout(() => setToast(null), 4200); }, []);
  // Every upgrade button leads to Plans & billing, where the owner pays in-app (or asks us to call when payments aren't set up).
  const upgrade = useCallback((tier, feature) => {
    api("/upgrade-click", { method: "POST", body: { tier, from_feature: feature } }).catch(() => {});
    nav(`/plans?tier=${tier}`);
  }, [nav]);

  if (me === undefined) return <div className="main muted">Loading…</div>;
  const ctx = { me, refresh, toast, upgrade, nav, setContact };
  const path = loc.pathname;
  const publicPaths = ["/", "/join", "/login"];
  let page;
  if (path === "/report" || path.startsWith("/report/")) {   // the ₹99 webinar tool: no login, whoever is (or isn't) logged in
    page = <Suspense fallback={<div className="main muted">Loading…</div>}><Day1 /></Suspense>;
  } else if (path === "/reset") {   // the "Forgot your password?" email's link: works logged in or out (it logs this account in)
    page = <Suspense fallback={<div className="main muted">Loading…</div>}><ResetPassword /></Suspense>;
  } else if (path === "/event" || path.startsWith("/event/")) {   // the live event link: no login until they save their pack
    page = <Suspense fallback={<div className="main muted">Loading…</div>}><Event /></Suspense>;
  } else if (path.startsWith("/k/")) {   // v2.3: the key-person questionnaire an employee fills in on their phone (no login)
    page = <Suspense fallback={<div className="main muted">Loading…</div>}><KeyPersonForm /></Suspense>;
  } else if (!me) {
    page = publicPaths.includes(path) ? (
      <Routes><Route path="/login" element={<Login />} /><Route path="*" element={<Landing />} /></Routes>
    ) : <Navigate to={`/login?next=${encodeURIComponent(path)}`} replace />;
  } else if (me.blocked) {
    page = (
      <div className="public"><div className="title-sheet"><span className="kicker">Team access</span><h1>Your access is <em>paused</em>.</h1>
        <p className="sub">{me.blocked}</p>
        <button className="btn" onClick={async () => { await api("/auth/logout", { method: "POST" }); window.location.href = "/"; }}>Log out</button></div></div>
    );
  } else if (me.user.role === "coach" && !me.viewing) {   // v2.5: a coach's own login has only their clients
    page = (
      <Shell me={me}>
        <Suspense fallback={<div className="muted">Loading…</div>}>
          <Routes>
            <Route path="/coach" element={<CoachClients />} />
            <Route path="/coach/clients/:id" element={<CoachClient />} />
            <Route path="*" element={<Navigate to="/coach" replace />} />
          </Routes>
        </Suspense>
      </Shell>
    );
  } else if (!me.progress.profile && me.user.role !== "admin" && !me.viewing && !me.workspace.is_team && path !== "/start" && path !== "/plans") {
    page = <Navigate to="/start" replace />;
  } else if (path === "/start" && !me.workspace.is_team && !me.viewing) {
    page = <Onboarding />;
  } else if (path === "/signup-form" && me.user.role === "owner" && !me.viewing && !me.workspace.is_team) {
    page = <Suspense fallback={<div className="main muted">Loading…</div>}><SignupForm /></Suspense>;
  } else if (me.signup_form?.required) {   // v2.5: sign up → business info → the 15 sign-up questions → the hub
    page = <Navigate to="/signup-form" replace />;
  } else if (publicPaths.includes(path)) {
    page = <Navigate to={me.user.role === "admin" && !me.progress.profile ? "/admin" : me.landing || "/home"} replace />;
  } else {
    page = (
      <Shell me={me}>
        <Suspense fallback={<div className="muted">Loading…</div>}>
        <Routes>
          {PAGES.map(([path, Page, feature, role]) => (
            <Route key={path} path={path} element={
              <TemplateSlot path={path}>
              <Gate feature={feature} role={role} kicker={me.feature_info?.[feature]?.label || "Locked"} what={me.feature_info?.[feature]?.what}
                title={feature && me.feature_info?.[feature] && !me.feature_info[feature].on ? <>This part of the hub is <em>switched off</em>.</> : undefined}>
                <Page />
              </Gate>
              </TemplateSlot>} />
          ))}
          <Route path="/studio" element={<Navigate to="/writer" replace />} />
          <Route path="/control" element={<Navigate to="/dashboard" replace />} />{/* the Control Room is the dashboard now */}
          {me.user.role === "admin" && <Route path="/admin" element={<Admin />} />}
          {me.user.role === "admin" && <Route path="/admin/reports" element={<AdminReports />} />}
          {me.user.role === "admin" && <Route path="/admin/features" element={<AdminFeatures />} />}
          {me.user.role === "admin" && <Route path="/admin/owners/:id" element={<AdminOwner />} />}
          {me.user.role === "admin" && <Route path="/admin/calls" element={<AdminCalls />} />}
          {me.user.role === "admin" && <Route path="/admin/day1" element={<AdminDay1 />} />}
          {me.user.role === "admin" && <Route path="/admin/event" element={<AdminEvent />} />}
          {me.user.role === "admin" && <Route path="/admin/recordings" element={<AdminRecordings />} />}
          {me.user.role === "admin" && <Route path="/admin/compliance" element={<AdminCompliance />} />}
          {me.user.role === "admin" && <Route path="/admin/email" element={<AdminEmail />} />}
          {me.user.role === "admin" && <Route path="/admin/onboarding" element={<AdminOnboarding />} />}
          {me.user.role === "admin" && <Route path="/admin/audit" element={<AdminAudit />} />}
          {me.user.role === "admin" && <Route path="/admin/coaches" element={<AdminCoaches />} />}
          {me.user.role === "admin" && <Route path="/admin/templates" element={<AdminTemplates />} />}
          {me.user.role === "admin" && <Route path="/admin/templates/:key" element={<AdminTemplateIndustry />} />}
          {me.user.role === "admin" && <Route path="/coach" element={<CoachClients />} />}
          {me.user.role === "admin" && <Route path="/coach/clients/:id" element={<CoachClient />} />}
          <Route path="*" element={<Navigate to={me.landing || "/home"} replace />} />
        </Routes>
        </Suspense>
      </Shell>
    );
  }
  return (
    <HubCtx.Provider value={ctx}>
      {page}
      {limit && me && <LimitModal detail={limit} me={me} upgrade={upgrade} onClose={() => setLimit(null)} />}
      {locked && me && (
        <Modal onClose={() => setLocked(null)}>
          <span className="kicker">{locked.tier_name}</span>
          <h2>This is part of <em>{locked.tier_name}</em>.</h2>
          <p className="sub">{locked.message}</p>
          <div className="row">
            {me.workspace?.role === "owner" && <button className="btn money" onClick={() => { setLocked(null); upgrade(locked.tier, locked.feature); }}>See {locked.tier_name}</button>}
            <button className="btn ghost" onClick={() => setLocked(null)}>Not now</button>
          </div>
        </Modal>
      )}
      {contact && (
        <Modal onClose={() => setContact(null)}>
          <span className="kicker">Upgrade</span>
          <h2>Our team will <em>call</em> you.</h2>
          <p className="sub">We've noted your interest. Someone from the OwnerDesk team will reach you on {localPhone(me?.user.phone)} to set it up.</p>
          <button className="btn" onClick={() => setContact(null)}>Done</button>
        </Modal>
      )}
      {toastMsg && <div className={`toast ${toastMsg.kind === "err" ? "err" : ""}`} role="status">{toastMsg.msg}</div>}
    </HubCtx.Provider>
  );
}
