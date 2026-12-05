import {useEffect, useState} from 'react';
import {ShoppingTask} from './ShoppingTask';
import {SystemPanel} from './SystemPanel';
import {ConversationPanel} from './ConversationPanel';
import {CatalogBrowser} from './CatalogBrowser';
import {catalogRequest} from './catalogRequest';
import type {Me, OrderRequest, OrderOutcome, Task, TaskSummary, CatalogResult} from './types';

class RequestError extends Error {
  constructor(message: string, readonly status: number) {super(message);}
}

type SubmittedSearch = {text: string; requestKey: string};

const example = '1 unit of grape, 1 packet of bath towel';

export function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [text, setText] = useState(example);
  const [task, setTask] = useState<Task | null>(null);
  const [history, setHistory] = useState<TaskSummary[]>([]);
  const [trace, setTrace] = useState<unknown>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [submittedSearch, setSubmittedSearch] = useState<SubmittedSearch | null>(null);
  const searchStorageKey = me?.csrf ? 'orchard.search.' + me.csrf : null;
  const [route, setRoute] = useState(() => window.location.hash.slice(1) || '/request');
  const [, page = 'request', taskId] = route.split('/');
  const activeTask = task?.taskId === taskId ? task : null;
  const review = ['conversation', 'review', 'confirmation'].includes(page);

  function navigate(path: string, replace = false) {
    if (window.location.hash !== '#' + path) {
      window.history[replace ? 'replaceState' : 'pushState'](null, '', '#' + path);
    }
    setRoute(path);
  }
  useEffect(() => {
    function changed() {setRoute(window.location.hash.slice(1) || '/request');}
    window.addEventListener('popstate', changed);
    window.addEventListener('hashchange', changed);
    return () => {window.removeEventListener('popstate', changed); window.removeEventListener('hashchange', changed);};
  }, []);
  useEffect(() => {
    window.scrollTo({top: 0, behavior: 'instant'});
    document.getElementById('page-title')?.focus();
  }, [route]);

  async function loadMe() {
    const response = await fetch('/api/me');
    if (!response.ok) throw Error('Could not load sign-in state.');
    setMe(await response.json());
  }
  useEffect(() => {void loadMe().catch(error => setError(error.message));}, []);

  async function post(path: string, body?: unknown, recordTrace = true) {
    const response = await fetch(path, {method: 'POST', headers: {
      'Content-Type': 'application/json', 'X-CSRF-Token': me?.csrf || '',
    }, body: body === undefined ? undefined : JSON.stringify(body)});
    const result = await response.json();
    if (recordTrace && result.trace) setTrace(result.trace);
    if (response.status === 401) await loadMe();
    if (!response.ok) throw new RequestError(result.error?.message || result.data?.error?.message || 'Request failed.', response.status);
    return result.data;
  }
  async function run(action: () => Promise<void>) {
    setBusy(true); setError('');
    try {await action(); return true;}
    catch (error) {setError(error instanceof Error ? error.message : 'Request failed.'); return false;}
    finally {setBusy(false);}
  }
  async function loadHistory() {
    const data = await post('/api/tasks', undefined, false);
    setHistory(data.tasks);
  }
  useEffect(() => {
    if (me?.signedIn) void loadHistory().catch(error => setError(error.message));
    if (searchStorageKey) {
      try {
        const saved = JSON.parse(sessionStorage.getItem(searchStorageKey) || 'null');
        if (saved && typeof saved.text === 'string' && typeof saved.requestKey === 'string') {
          setText(saved.text);
          void search(saved);
        }
      } catch { /* Storage may be unavailable; server-side task history still works. */ }
    }
  }, [me?.csrf]);

  function showTask(data: Task, replace = false) {
    setTask(data);
    navigate(`/${['clarifying', 'processing'].includes(data.status) ? 'conversation' : data.status === 'awaiting_approval' ? 'review' : 'confirmation'}/${data.taskId}`, replace);
  }
  function startRequest(edit = false) {
    setText(edit && task ? task.request : '');
    setTask(null); setTrace(null); setError(''); navigate('/request');
  }
  useEffect(() => {
    if (!me?.signedIn || !review || !taskId) return;
    if (activeTask) {
      const expected = ['clarifying', 'processing'].includes(activeTask.status) ? 'conversation' : activeTask.status === 'awaiting_approval' ? 'review' : 'confirmation';
      if (!(activeTask.status === 'awaiting_approval' && page === 'conversation') && page !== expected) navigate(`/${expected}/${taskId}`, true);
    } else {
      void openTask(taskId, true);
    }
  }, [route, me?.csrf]);
  async function search(saved?: SubmittedSearch) {
    const submission = saved || {text, requestKey: crypto.randomUUID()};
    setSubmittedSearch(submission);
    try {if (searchStorageKey) sessionStorage.setItem(searchStorageKey, JSON.stringify(submission));} catch {}
    await run(async () => {
      try {
        showTask(await post('/api/search', submission));
        clearSubmittedSearch();
        void loadHistory().catch(() => {});
      } catch (error) {
        if (error instanceof RequestError && error.status < 500) clearSubmittedSearch();
        throw error;
      }
    });
  }
  function clearSubmittedSearch() {
    setSubmittedSearch(null);
    try {if (searchStorageKey) sessionStorage.removeItem(searchStorageKey);} catch {}
  }
  useEffect(() => {
    if (!me?.signedIn || activeTask?.status !== 'processing') return;
    let cancelled = false;
    let timer: number;
    async function check() {
      try {
        const saved = await post('/api/task/' + encodeURIComponent(taskId), undefined, false);
        if (!cancelled) {
          showTask(saved, true); setError('');
          if (saved.status !== 'processing') void loadHistory().catch(() => {});
        }
      } catch (failure) {
        if (!cancelled) setError(failure instanceof Error ? failure.message : 'Could not check the saved request.');
      }
      if (!cancelled) timer = window.setTimeout(check, 2000);
    }
    timer = window.setTimeout(check, 1000);
    return () => {cancelled = true; window.clearTimeout(timer);};
  }, [taskId, activeTask?.status, me?.csrf]);
  async function openTask(id: string, replace = false) {
    await run(async () => {showTask(await post('/api/task/' + encodeURIComponent(id)), replace);});
  }
  async function order(body: OrderRequest): Promise<OrderOutcome> {
    let outcome: OrderOutcome = 'unknown';
    await run(async () => {
      try {
        showTask(await post('/api/order', body));
        outcome = 'confirmed';
        void loadHistory().catch(() => {});
      } catch (error) {
        // A definitive rejection can be revised. Network/server failures stay retryable.
        if (error instanceof RequestError && error.status < 500) outcome = 'rejected';
        throw error;
      }
    });
    return outcome;
  }
  async function reply(text: string, messageKey: string, expectedRevision: number) {
    if (!activeTask) return false;
    return run(async () => {showTask(await post('/api/conversation/' + activeTask.taskId, {text, messageKey, expectedRevision})); void loadHistory().catch(() => {});});
  }
  async function catalogSearch(query: string, category: string, offset: number): Promise<CatalogResult> {
    return post('/api/catalog/search', {query, category: category || null, offset}, false);
  }
  async function signOut() {
    await run(async () => {
      await post('/api/logout'); clearSubmittedSearch(); setTask(null); setTrace(null); setHistory([]); navigate('/request', true); await loadMe();
    });
  }

  return <div className="shell">
    <header><a className="brand" href="/" aria-label="Orchard home"><span className="brand-mark">o.</span>
      orchard</a>
      <span className="badge">SafeOSE / shopping agents</span></header>
    <main>
      <section className="intro">
        <nav className="flow-steps" aria-label="Shopping progress">
          {['Request', 'Clarify & review', 'Confirmation'].map((label, index) => <span key={label}
            aria-current={(review ? page === 'confirmation' ? 2 : 1 : 0) === index ? 'step' : undefined}>
            <b>{index + 1}</b>{label}</span>)}
        </nav>
        <h1 id="page-title" tabIndex={-1}>{!review ? <>Tell us what’s<br/><em>on your list.</em></> : page === 'conversation' ? <>Let’s get<br/><em>your list right.</em></> : page === 'review' ?
          <>Review your<br/><em>options.</em></> : activeTask?.status === 'declined' ? <>No order<br/><em>placed.</em></> : activeTask?.order ? <>Your order,<br/><em>confirmed.</em></> : <>Check your<br/><em>order status.</em></>}</h1>
      </section>
      <section className="workspace" aria-label="Shopping workspace">
        <div className="session"><div><span className={'dot ' + (me?.signedIn ? 'active' : '')}></span>
          <strong>{me?.signedIn ? `Shopping as ${me.name}` : 'Start with a shopper'}</strong>
          <span className="muted"> · $50 transaction limit</span></div>
          {me?.signedIn && <button className="link" disabled={busy} onClick={signOut}>Sign out</button>}
        </div>
        {me?.authMode === 'preview' && <div className="preview-note"><strong>Local preview</strong> · Signed test credentials and SQLite. This mode does not demonstrate OAuth sign-in.</div>}
        {!me ? <p role="status">Loading sign-in…</p> : !me.signedIn ? <div className="signin">
          <h2>Sign in to shop.</h2>
          {me.authMode === 'keycloak' ? <a className="primary" href="/auth/login">Sign in →</a> :
            <div className="actions">{['alice', 'bob'].map(name => <button className="primary" key={name} disabled={busy}
              onClick={() => run(async () => {await post(`/auth/preview/${name}`); await loadMe();})}>
              Preview as {name === 'alice' ? 'Alice' : 'Bob'} →</button>)}</div>}
        </div> : !review ? <>
          <form className="request-form" onSubmit={event => {event.preventDefault(); void search();}}>
            <label htmlFor="request">What would you like?</label>
            <textarea id="request" value={text} maxLength={1000} onChange={event => setText(event.target.value)} disabled={busy} rows={3}/>
            <div className="request-bottom"><span className="hint">Describe what you need. I’ll ask if something is unclear.<br/>USD budget · $50 transaction limit.</span>
              <button className="primary" disabled={busy || Boolean(submittedSearch) || !text.trim()} type="submit">{busy ? 'Working…' : 'Find options →'}</button></div>
          </form>
          {submittedSearch && <p role="status">{busy ? 'Understanding your request. Refreshing will resume this same submission.' : 'The result is uncertain. Resume the same request to check what was saved.'}</p>}
          {submittedSearch && !busy && <button className="secondary" onClick={() => void search(submittedSearch)}>Resume submitted request</button>}
          <CatalogBrowser search={catalogSearch} useProduct={name => {setText(catalogRequest(name)); document.getElementById('request')?.focus();}}/>
          <details className="resume"><summary>Recent requests & orders</summary>
            <div className="history">{history.length ? history.map(item => <button key={item.id} className="history-item" disabled={busy}
              onClick={() => openTask(item.id)}><span>{item.request}</span><b>{item.status === 'ordered' ? 'Ordered ✓' : item.status === 'declined' ? 'Declined' : item.status === 'processing' ? 'Understanding request' : item.status === 'clarifying' ? 'Needs a reply' : 'Awaiting approval'}</b></button>) : <p>No tasks yet.</p>}</div>
          </details>
        </> : <>
          {activeTask ? <>
            {activeTask.status === 'processing' ? <div className="conversation" role="status">
              <h2>Understanding your request…</h2>
              <p>{activeTask.request}</p>
              <p>Your original request is saved. This page checks for the result automatically; you can refresh safely.</p>
            </div> : page === 'conversation' || activeTask.status === 'clarifying' ? <>
              <div className="conversation-nav actions">
                {activeTask.status === 'awaiting_approval' && <button className="secondary" disabled={busy}
                  onClick={() => navigate('/review/' + activeTask.taskId)}>← Return to offers</button>}
                <button className="secondary" disabled={busy} onClick={() => startRequest()}>Start another request</button>
              </div>
              <ConversationPanel key={`${activeTask.taskId}:${activeTask.revision}`} task={activeTask} busy={busy} send={reply}/>
            </> : <ShoppingTask key={`${activeTask.taskId}:${activeTask.revision}`} task={activeTask} busy={busy} submit={order}
              back={() => activeTask.draft ? navigate('/conversation/' + activeTask.taskId) : startRequest(true)} startNew={() => startRequest()}
              decline={async () => {await run(async () => {showTask(await post('/api/decline/' + activeTask.taskId)); void loadHistory().catch(() => {});});}}/>}
          </> :
            <div className="signin"><p role="status">{busy ? 'Loading request…' : 'This request could not be opened.'}</p>
              <button className="secondary" onClick={() => startRequest()}>Back to request</button></div>}
        </>}
        {error && <div className="error" role="alert">{error}{activeTask && <button className="secondary" disabled={busy}
          onClick={() => void openTask(activeTask.taskId)}>Reload saved conversation</button>}</div>}
      </section>
      <SystemPanel/>
      {review && trace !== null && <details className="trace"><summary>NLIP messages (credentials redacted)</summary>
        <p className="hint">Task: {task?.taskId || '—'} · Interpreter: {task?.interpreter || '—'}</p>
        <pre>{JSON.stringify(trace, null, 2)}</pre>
      </details>}
    </main>
    <footer><span>ORCHARD / SAFEOSE</span><span>Mock orders only · no payment or delivery.</span></footer>
  </div>;
}
