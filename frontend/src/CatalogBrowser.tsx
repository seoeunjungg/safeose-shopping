import {useState} from 'react';
import {money, packageLabel, type CatalogResult} from './types';

type Props = {search: (query: string, category: string, offset: number) => Promise<CatalogResult>; useProduct: (name: string) => void};

export function CatalogBrowser({search, useProduct}: Props) {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [result, setResult] = useState<CatalogResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function load(offset = 0) {
    setBusy(true); setError('');
    try {setResult(await search(query, category, offset));}
    catch (error) {setError(error instanceof Error ? error.message : 'Catalog unavailable.');}
    finally {setBusy(false);}
  }
  return <details className="resume catalog-browser" onToggle={event => {
    if (event.currentTarget.open && !result && !busy) void load();
  }}><summary>Browse the product catalog</summary>
    <p className="hint">13,000+ historical listings. Snapshot prices and mock availability; no live store connection.</p>
    <form className="catalog-search" onSubmit={event => {event.preventDefault(); void load();}}>
      <input aria-label="Search products" value={query} placeholder="Bath towels, shampoo, cereal…" maxLength={180}
        onChange={event => setQuery(event.target.value)}/>
      <select aria-label="Product category" value={category} onChange={event => setCategory(event.target.value)}>
        <option value="">All categories</option>
        {result?.categories.map(group => <option key={group.name} value={group.name}>{group.name} ({group.count.toLocaleString()})</option>)}
      </select>
      <button className="secondary" disabled={busy}>{busy ? 'Searching…' : 'Search'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <><p className="hint">{result.total.toLocaleString()} matching listings</p>
      <div className="catalog-products">{result.products.map(product => <article key={product.id}>
        <h3>{product.name}</h3><p>{packageLabel(product.package)}</p>
        <div><strong>{money(product.totalCents)}</strong>{product.totalCents > 5000 && <span className="hint">Above the $50 order limit</span>}<button className="secondary"
          onClick={() => useProduct(product.name)}>Use as request</button></div>
      </article>)}</div>
      {!result.products.length && <p>No exact matches. Try a product name or a different category.</p>}
      <div className="actions"><button className="secondary" disabled={busy || result.offset === 0}
        onClick={() => void load(Math.max(0, result.offset - 20))}>← Previous</button>
        <button className="secondary" disabled={busy || result.offset + 20 >= result.total}
          onClick={() => void load(result.offset + 20)}>Next →</button></div>
    </>}
  </details>;
}
