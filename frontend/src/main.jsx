import React, { useCallback, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const stages = ['triage', 'investigation', 'review', 'report'];
const human = value => value.replaceAll('_', ' ');
const formatTime = value => new Date(value * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

function App() {
  const [key, setKey] = useState('');
  const [connected, setConnected] = useState(false);
  const [incidents, setIncidents] = useState([]);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [comment, setComment] = useState('');
  const [tab, setTab] = useState('report');
  const [mode, setMode] = useState('');
  const [showInput, setShowInput] = useState(false);
  const [input, setInput] = useState('');
  const requestVersion = useRef(0);
  const api = useCallback(async (path, options = {}) => {
    const response = await fetch(path, { ...options, headers: { 'Content-Type': 'application/json', 'X-API-Key': key, ...options.headers } });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Request rejected (${response.status}). Check your input.`);
    return data;
  }, [key]);

  const refresh = useCallback(async () => {
    const version = ++requestVersion.current;
    const [list, health] = await Promise.all([api('/api/incidents'), api('/health/ready')]);
    const id = selected || list[0]?.id;
    const nextDetail = id ? await api(`/api/incidents/${id}`) : null;
    if (version !== requestVersion.current) return;
    setIncidents(list); setMode(health.mode); setDetail(nextDetail);
    if (!selected && id) setSelected(id);
    setConnected(true); setError('');
  }, [api, selected]);

  useEffect(() => {
    if (!connected) return;
    let alive = true;
    const poll = () => refresh().catch(e => { if (alive) setError(e.message); });
    poll();
    const timer = setInterval(poll, 2500);
    return () => { alive = false; clearInterval(timer); requestVersion.current++; };
  }, [connected, refresh]);

  async function act(fn) {
    setBusy(true); setError('');
    try { await fn(); } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function replay() {
    const fixtures = await api('/api/fixtures');
    const fixture = fixtures.find(item => item.alert_id === 'bad-deployment') || fixtures[0];
    fixture.alert_id = `demo-${crypto.randomUUID()}`;
    const result = await api('/api/incidents', { method: 'POST', body: JSON.stringify(fixture) });
    setSelected(result.id); setDetail(null);
    setIncidents(await api('/api/incidents'));
  }
  async function review(decision) {
    const result = await api(`/api/incidents/${selected}/reviews`, { method: 'POST', body: JSON.stringify({ decision, comment, expected_revision: detail.revision }) });
    setDetail(result); setComment(''); await refresh();
  }
  const report = detail?.checkpoints?.report;
  const completed = Object.keys(detail?.checkpoints || {}).length;
  const attempts = detail?.attempts || [];
  const elapsed = attempts.reduce((sum, attempt) => sum + (attempt.metrics.elapsed_ms || 0), 0);
  const priced = attempts.filter(item => item.status === 'completed');
  const unknownCost = priced.some(item => item.metrics.estimated_cost_usd == null);
  const cost = priced.reduce((sum, item) => sum + (item.metrics.estimated_cost_usd || 0), 0);
  const evidence = detail?.payload?.events || [];
  const citations = ids => <span className="citations">{ids.map(id => <button key={id} title="Show source evidence" onClick={() => setTab('evidence')}>↗ {id}</button>)}</span>;

  return <div className="shell">
    <aside className="sidebar">
      <a className="brand" href="/"><span className="brand-icon">i<span>o</span></span>incident<span>ops</span></a>
      <div className="workspace-label">WORKSPACE <span>01</span></div>
      <div className="nav-active"><span>▤</span> Investigations <small>{incidents.length}</small></div>
      <div className="sidebar-caption">RECENT INCIDENTS</div>
      <div className="incident-list">{incidents.map(item => <button className={`incident-item ${selected === item.id ? 'selected' : ''}`} key={item.id} onClick={() => { setSelected(item.id); setDetail(null); setComment(''); }}>
        <span className={`dot ${item.status}`}></span><span><strong>{item.title}</strong><small>{item.service} · {formatTime(item.created_at)}</small></span>
      </button>)}</div>
      {!incidents.length && <p className="sidebar-empty">Your investigations will appear here.</p>}
      <div className="sidebar-bottom"><span className="online-dot"></span> {connected ? `${mode} workspace` : 'Not connected'}<small>Evidence before conclusions.</small></div>
    </aside>
    <div className="main-shell">
      <header><span>Workspace <span className="slash">/</span> Investigations</span><span className="header-note">HUMAN-GUIDED OPERATIONS</span></header>
      <main>
        <div className="page-heading"><div><p className="eyebrow">INCIDENT RESPONSE, WITH CONTEXT</p><h1>Investigation workspace<span>.</span></h1><p>From scattered signals to an evidence-backed next step.</p></div><button className="primary" disabled={!connected || busy} onClick={() => act(replay)}>＋ Replay sample incident</button></div>
        <div role="status" aria-live="polite">{error && <div className="error">{error}</div>}</div>
        {!connected ? <section className="connect-card"><span className="eyebrow">CONNECT YOUR WORKSPACE</span><h2>Start with the evidence.</h2><p>Enter the service API key from your local environment. It stays in memory for this session.</p><form onSubmit={e => { e.preventDefault(); act(refresh); }}><label htmlFor="api-key">Service API key</label><div className="connect-row"><input autoComplete="off" id="api-key" type="password" value={key} onChange={e => setKey(e.target.value)} placeholder="Your APP_API_KEY" required minLength={24}/><button className="primary" disabled={busy}>Connect workspace ↗</button></div></form><p className="fine">Demo mode runs scripted responses through the real CrewAI workflow.</p></section> : <>
          <div className="stats"><Stat label="INVESTIGATIONS" value={incidents.length} note="Latest 100 incidents"/><Stat label="STAGES SAVED" value={`${completed} / 4`} note="Durable checkpoints"/><Stat label="AGENT TIME" value={`${(elapsed / 1000).toFixed(1)}s`} note="Saved stage attempts"/><Stat label="ESTIMATED COST" value={unknownCost ? 'Unpriced' : `$${cost.toFixed(4)}`} note={mode === 'demo' ? 'Scripted demo · no provider calls' : 'Configured token prices'}/></div>
          <div className="toolbar"><span><i className="online-dot"></i> {mode === 'demo' ? 'SCRIPTED DEMO' : 'LIVE MODEL'} <small>· {detail ? `Revision ${detail.revision}` : 'Ready for an incident'}</small></span><button className="text-button" onClick={() => setShowInput(!showInput)}>↥ Submit incident JSON</button></div>
          {showInput && <section className="panel input-panel"><label htmlFor="incident-json">Incident payload</label><textarea id="incident-json" rows={8} value={input} onChange={e => setInput(e.target.value)} placeholder="Paste an IncidentInput JSON payload"/><button className="primary" disabled={busy} onClick={() => act(async () => { const data = JSON.parse(input); const result = await api('/api/incidents', { method: 'POST', body: JSON.stringify(data) }); setSelected(result.id); setShowInput(false); setInput(''); setIncidents(await api('/api/incidents')); })}>Queue investigation</button></section>}
          {!detail ? <section className="empty panel"><span className="empty-icon">⌁</span><h2>{selected ? 'Loading investigation…' : 'Ready when the next signal arrives.'}</h2><p>{selected ? 'Fetching the latest persisted state.' : 'Replay a sample checkout failure or submit your own incident evidence.'}</p></section> : <>
            <section className="incident-heading"><div><p className="eyebrow">{detail.payload.service} <span> / {detail.id.slice(0, 8)}</span></p><h2>{detail.payload.title}</h2></div><span className={`status ${detail.status}`}>{human(detail.status)}</span></section>
            <div className="stages">{stages.map((stage, index) => <div key={stage} className={detail.checkpoints[stage] ? 'done' : ''}><span>{detail.checkpoints[stage] ? '✓' : `0${index + 1}`}</span><strong>{human(stage)}</strong><small>{detail.checkpoints[stage] ? 'Checkpoint saved' : detail.status === 'running' && index === completed ? 'Investigating…' : 'Pending'}</small></div>)}</div>
            <div className="content-grid"><section className="panel investigation-panel"><div className="tabs">{['report', 'evidence', 'activity'].map(item => <button className={tab === item ? 'active' : ''} key={item} onClick={() => setTab(item)}>{item === 'report' ? 'Investigation report' : item === 'evidence' ? `Evidence · ${evidence.length}` : 'Activity log'}</button>)}</div>
              {tab === 'report' && (report ? <article><div className="report-label">POSTMORTEM DRAFT <span>REQUIRES OPERATOR REVIEW</span></div><h3>What happened</h3><p>{report.summary.statement} {citations(report.summary.evidence_ids)}</p><h3>Probable cause</h3><div className="cause">{report.probable_cause.statement}{citations(report.probable_cause.evidence_ids)}</div><h3>Incident timeline</h3><div className="timeline">{report.timeline.map((item, i) => <div key={i}><span className="timeline-number">{String(i + 1).padStart(2, '0')}</span><p>{item.statement} {citations(item.evidence_ids)}</p></div>)}</div><h3>Proposed mitigation</h3><p>{report.mitigation_proposal}</p><h3>Verify recovery</h3><ul>{report.verification_steps.map(step => <li key={step}>{step}</li>)}</ul><div className="uncertainty"><strong>Uncertainty & limitations</strong><p>{report.uncertainty}</p></div></article> : <div className="empty"><span className="empty-icon">⌁</span><h3>{detail.status === 'failed' ? 'Investigation needs attention.' : 'Connecting the evidence.'}</h3><p>Stage results are saved as the worker progresses. The report appears after all four stages complete.</p>{detail.status === 'failed' && <button className="primary" onClick={() => act(async () => { await api(`/api/incidents/${selected}/retry`, { method: 'POST' }); await refresh(); })} disabled={busy}>Retry from checkpoint</button>}</div>)}
              {tab === 'evidence' && <article>{evidence.map(event => <div className="evidence-card" key={event.id}><div><span className="evidence-kind">{event.kind}</span><code>{event.id}</code><time>{new Date(event.timestamp).toLocaleTimeString()}</time></div><p>{event.message}</p></div>)}</article>}
              {tab === 'activity' && <article>{detail.audit.map((event, index) => <div className="audit" key={index}><span>{human(event.action)}</span><small>{formatTime(event.created_at)} {event.detail.stage && `· ${event.detail.stage}`}</small></div>)}</article>}
            </section><aside className="right-column"><section className="panel review-panel"><span className="eyebrow">HUMAN REVIEW</span><h3>Your judgment.<br/>The next step.</h3><p>Approve the report, request a revision, or reject the findings. Approval records a decision; it executes no infrastructure changes.</p><label htmlFor="review-comment">Review comment</label><textarea id="review-comment" rows={4} value={comment} onChange={e => setComment(e.target.value)} placeholder="What should the investigation consider?" maxLength={2000}/><button className="primary" disabled={busy || !comment.trim() || detail.status !== 'awaiting_review'} onClick={() => act(() => review('approve'))}>✓ Approve report</button><div className="review-actions"><button disabled={busy || !comment.trim() || detail.status !== 'awaiting_review'} onClick={() => act(() => review('revise'))}>Request revision</button><button disabled={busy || !comment.trim() || detail.status !== 'awaiting_review'} onClick={() => act(() => review('reject'))}>Reject</button></div></section><section className="principle"><span>↗</span><h4>Every claim needs a source.</h4><p>Citations link to uploaded evidence. They establish provenance, not proof of causation.</p></section></aside></div>
          </>}
        </>}
        <footer><span>IncidentOps AI <span> / </span> Investigation, made accountable.</span><a href="/docs" target="_blank" rel="noreferrer">API reference ↗</a></footer>
      </main>
    </div>
  </div>;
}
function Stat({ label, value, note }) { return <div className="stat"><span>{label}</span><strong>{value}</strong><small>{note}</small></div>; }
createRoot(document.getElementById('root')).render(<App/>);
