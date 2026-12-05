import {useState} from 'react';
import {quantity, money, type Task} from './types';

type Props = {task: Task; busy: boolean; send: (text: string, key: string, revision: number) => Promise<boolean>};

export function ConversationPanel({task, busy, send}: Props) {
  const [text, setText] = useState('');
  const [pending, setPending] = useState<{text: string; key: string; revision: number} | null>(null);
  async function reply(value: string) {
    if (busy || !value.trim()) return;
    const message = pending || {text: value.trim(), key: crypto.randomUUID(), revision: task.revision};
    setPending(message);
    if (await send(message.text, message.key, message.revision)) {setText(''); setPending(null);}
  }
  return <section className="conversation" aria-label="Shopping conversation">
    <div className="messages" aria-live="polite">
      {task.messages.slice(-8).map(message => <div key={message.id} className={'message ' + message.role}>
        <span>{message.role === 'user' ? 'You' : 'Shopping agent'}</span><p>{message.text}</p>
      </div>)}
    </div>
    {task.draft?.items.length ? <div className="saved-list"><strong>Saved list{task.draft.budgetCents != null ? ` · Budget ${money(task.draft.budgetCents)}` : ''}</strong>
      <ul>{task.draft.items.map((item, index) => <li key={index}>
        {quantity(item.amount, item.unit)} · {item.query}{item.organic ? ' · organic' : ''}
      </li>)}</ul></div> : null}
    {task.draft?.retryOriginal && <button className="secondary" disabled={busy || Boolean(pending)} onClick={() => void reply(task.request)}>Try original request again</button>}
    {!pending && Boolean(task.draft?.suggestions?.length) && <div className="actions suggestions">
      {task.draft!.suggestions!.map(suggestion => <button className="secondary" key={suggestion} disabled={busy}
        onClick={() => void reply(suggestion)}>{suggestion}</button>)}
    </div>}
    {Boolean(task.draft?.alternatives?.length) && <div className="alternatives">
      <p className="hint">Different products to consider — nothing is substituted automatically. Prices below are per listing.</p>
      {task.draft!.alternatives!.map(alternative => <div key={alternative.message}>
        <p>{alternative.name} · {money(alternative.priceCents)}</p>
        <button className="secondary" disabled={busy || Boolean(pending)} onClick={() => void reply(alternative.message)}>Use this alternative</button>
      </div>)}
    </div>}
    <form onSubmit={event => {event.preventDefault(); void reply(text);}}>
      <label htmlFor="reply">Reply or change your list</label>
      <textarea id="reply" rows={2} maxLength={1000} value={pending?.text || text} disabled={busy || Boolean(pending)}
        placeholder="One serving, add shampoo, or set budget to $20…" onChange={event => setText(event.target.value)}/>
      <div className="request-bottom"><span className="hint">Changes create fresh offers and require new approval.</span>
        <button className="primary" disabled={busy || !(pending?.text || text).trim()}>
          {busy ? 'Thinking…' : pending ? 'Retry same reply →' : 'Send →'}</button></div>
    </form>
    {pending && !busy && <button className="secondary" onClick={() => {setText(pending.text); setPending(null);}}>Edit reply</button>}
  </section>;
}
