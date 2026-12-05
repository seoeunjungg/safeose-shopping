import {useEffect, useState} from 'react';
import {money, quantity, packageLabel, type Task, type OrderRequest, type OrderOutcome} from './types';

type Props = {
  task: Task;
  busy: boolean;
  decline: () => Promise<void>;
  back: () => void;
  startNew: () => void;
  submit: (body: OrderRequest) => Promise<OrderOutcome>;
};

export function ShoppingTask({task, busy, submit, decline, back, startNew}: Props) {
  const [chosen, setChosen] = useState<string | null>(null);
  const [payment, setPayment] = useState(task.paymentReferences[0] || '');
  const [approved, setApproved] = useState(false);
  const [pending, setPending] = useState<OrderRequest | null>(null);
  const offer = task.offers.find(item => item.id === chosen);
  const complete = Boolean(task.order);
  const closed = complete || task.status === 'declined';

  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const expired = Boolean(offer && offer.expiresAt * 1000 <= now);

  async function approve() {
    if (!offer || !approved || !payment || expired && !pending) return;
    const body = pending || {
      taskId: task.taskId, offerId: offer.id, offerVersion: offer.version,
      paymentAccount: payment, approvedMaxCents: offer.totalCents,
      idempotencyKey: crypto.randomUUID(),
    };
    setPending(body); // Reuse these exact arguments after a timeout or lost response.
    if (await submit(body) === 'rejected') {setPending(null); setApproved(false);}
  }

  return <section className="results" aria-label="Product options">
    {!closed && <button className="secondary" disabled={busy || Boolean(pending)} onClick={back}>{task.draft ? '← Revise request' : '← Edit request'}</button>}
    <div className="section-heading">
      <div>
        <h2>{complete ? 'Your order' : closed ? 'Offers declined' : 'Choose an option'}</h2></div>
      <span className="badge">Replica {task.replica}</span>
    </div>
    {task.catalog === 'synthetic' && <p className="preview-note">Legacy synthetic test task · its prices are fixtures, not USDA observations.</p>}
    <p className="hint">Original request: {task.request}</p>
    {task.constraints && <div className="interpreted"><strong>Requested:</strong>{' '}
      {task.constraints.items?.map(item => `${quantity(item.grams ?? item.amount, item.grams ? 'grams' : item.unit)} ${(item.query || item.kind || 'product').replaceAll('_', ' ')}`).join(' + ') ||
        `${task.constraints.grams ? Math.round(task.constraints.grams) + ' g' : task.constraints.servings + ' servings'} ${task.constraints.kind || 'fruit'}`}
      {task.constraints.organic ? ' · organic' : ''}{task.constraints.seasonal ? ' · November selection' : ''}
      {' · Budget ' + money(task.constraints.budget_cents)}
    </div>}
    <div className={complete ? "offers confirmed-offer" : "offers"}>
      {(complete ? task.offers.filter(item => item.id === task.order?.offerId) : closed ? [] : task.offers).map((item, index) => <button type="button" key={item.id}
        className={'offer ' + (chosen === item.id || task.order?.offerId === item.id ? 'selected' : '')}
        disabled={busy || closed || Boolean(pending) || item.expiresAt * 1000 <= now}
        aria-pressed={chosen === item.id || task.order?.offerId === item.id}
        onClick={() => {setChosen(item.id); setApproved(false);}}>
        <div className="offer-top"><span className="fruit">{item.name.toLowerCase().includes('apple') ? '◉' : '♧'}</span>
          <span className="offer-number">0{index + 1}</span></div>
        <div className="tags">{item.organic && <span>Organic</span>}{item.seasonal && <span>November selection</span>}</div>
        <h3>{item.name}</h3>
        {item.items?.map((line, i) => <p key={i}>{line.quantity} × {line.name} · {packageLabel(line.package)} · {money(line.totalCents)}</p>)}
        {!item.items?.length && <p>{item.quantity} × {packageLabel(item.package)}</p>}{item.servings !== null && <p>About {item.servings} produce servings total</p>}
        <div className="offer-bottom"><strong>{money(item.totalCents)}</strong>
          <span>{closed ? '' : chosen === item.id ? 'Selected ✓' : 'Select ○'}</span></div>
      </button>)}
    </div>
    {task.offers.some(item => item.source) && <details className="source-note"><summary>Price sources & assumptions</summary><p>
      Catalog sources: <a href="https://www.ams.usda.gov/mnreports/fvwretail.pdf" target="_blank" rel="noreferrer">USDA produce snapshot</a> and
      {' '}<a href="https://archive.ics.uci.edu/dataset/352/online-retail" target="_blank" rel="noreferrer">UCI retail dataset (CC BY 4.0)</a> and
      {' '}<a href="https://www.kaggle.com/datasets/promptcloud/walmart-product-data-2019" target="_blank" rel="noreferrer">PromptCloud retail snapshot (CC0)</a>.
      USDA prices are advertised averages from Nov 20, 2026. UCI items use historical GBP observations with a fixed illustrative 1.25 USD/GBP conversion—demo prices, not current store quotes. The larger retail catalog uses historical 2019 USD listing prices. No live inventory or retailer connection.
      Per-pound grapes/bananas use app-defined 1 lb portions. Produce servings use 150 g; the November filter is app-defined.
      </p></details>}
    {!closed && task.offers.some(item => item.expiresAt * 1000 <= now) && <p className="notice" role="status">Offers expire after 30 minutes. Revise your request and send it again for fresh offers.</p>}
    {!closed && <button className="link" disabled={busy || Boolean(pending)} onClick={() => void decline()}>Decline all offers</button>}
    {task.status === 'declined' && <p className="notice" role="status">No order was placed.</p>}
    {!closed && offer && <div className="approval">
      <h3>Confirm your selection</h3>
      <p>{offer.quantity} × {offer.name} · <strong>{money(offer.totalCents)} total</strong></p>
      {offer.items?.map((line, i) => <p key={i}>{line.quantity} × {line.name} · {packageLabel(line.package)} · {money(line.totalCents)}</p>)}
      {task.paymentReferences.length === 1 ? <p className="hint">Payment reference: {payment}</p> : <label className="payment">Payment reference
        <select value={payment} disabled={busy || Boolean(pending)}
          onChange={event => {setPayment(event.target.value); setApproved(false);}}>
          {task.paymentReferences.map(reference => <option key={reference}>{reference}</option>)}
        </select>
      </label>}
      <label className="consent"><input type="checkbox" checked={approved}
        disabled={busy || Boolean(pending)} onChange={event => setApproved(event.target.checked)}/>
        I approve this mock order for {money(offer.totalCents)}.</label>
      <button className="primary" disabled={busy || !approved || !payment || expired && !pending} onClick={() => void approve()}>
        {busy ? 'Submitting…' : pending ? 'Retry same approved purchase →' : 'Place mock order'}
      </button>
      {pending && <p className="hint">Retry safely, or reopen this request from recent orders to check its status.</p>}
    </div>}
    {task.order && <div className="confirmation" role="status">
      <span className="check">✓</span><div><h3>Mock order confirmed</h3>
        <p>{task.order.id} · {money(task.order.totalCents)} · created by replica {task.order.createdByReplica}</p>
      </div>
    </div>}
    {closed && <button className="primary" disabled={busy} onClick={startNew}>Start a new request →</button>}
    <details className="task-trail"><summary>Task activity</summary>
      <ol>{task.events.map((event, index) => <li key={index}>
        <b>Replica {event.replica}</b> {event.kind === 'offered' ? 'saved product offers' : event.kind === 'declined' ? 'recorded declined offers' : event.kind === 'revised' ? 'saved a conversation revision' : 'placed the approved order'}
        <time>{new Date(event.at * 1000).toLocaleTimeString()}</time>
      </li>)}</ol>
    </details>
  </section>;
}
