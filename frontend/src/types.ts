export type Offer = {
  id: string; version: number; name: string; package: string; quantity: number;
  servings: number | null; totalCents: number; organic: boolean; seasonal: boolean; expiresAt: number;
  items?: {name: string; package: string; quantity: number; totalCents: number}[];
  source: {publisher: string; date: string; url: string; page: number; priceBasis: string; seasonalityBasis: string; sourceCurrency?: string; packageBasis?: string} | null;
};
export type Order = {
  id: string; offerId: string; totalCents: number; currency: string; createdByReplica: string;
};
export type Task = {
  revision: number;
  draft?: {items: {query: string; amount: number | null; unit: string | null; organic: boolean}[]; question: string; budgetCents?: number | null; retryOriginal?: boolean; suggestions?: string[]; alternatives?: {name: string; priceCents: number; message: string}[]} | null;
  messages: {id: number; role: string; text: string; replica: string; revision: number}[];
  taskId: string; request: string; status: string; catalog: string; offers: Offer[]; budgetCents: number;
  limitCents: number; paymentReferences: string[]; replica: string; order: Order | null;
  constraints: {grams: number | null; servings: number | null; budget_cents: number; organic: boolean; seasonal: boolean; kind: string | null; items?: {kind: string | null; query?: string; grams?: number; amount?: number; unit?: string}[] | null} | null;
  interpreter: string;
  events: {kind: string; replica: string; at: number}[];
};
export type TaskSummary = {id: string; request: string; status: string; createdAt: number};
export type Me = {signedIn: boolean; name: string | null; csrf: string | null; authMode: string};
export type OrderRequest = {
  taskId: string; offerId: string; offerVersion: number; paymentAccount: string;
  approvedMaxCents: number; idempotencyKey: string;
};
export const money = (cents: number) => new Intl.NumberFormat('en-US', {
  style: 'currency', currency: 'USD',
}).format(cents / 100);

export type CatalogResult = {total: number; offset: number; products: Pick<Offer, 'id' | 'name' | 'package' | 'totalCents' | 'source'>[]; categories: {name: string; count: number}[]};

export function quantity(amount: number | null | undefined, unit: string | null | undefined) {
  if (amount == null || !unit) return 'Quantity needed';
  const label = ({units: 'item', packages: 'package', servings: 'serving', grams: 'g', milliliters: 'ml'} as Record<string, string>)[unit] || unit;
  return `${amount} ${label}${amount !== 1 && !['g', 'ml'].includes(label) ? 's' : ''}`;
}
export const packageLabel = (value: string) => value.replace(/\b1 unit\(s\)/g, '1 item').replace(/unit\(s\)/g, 'items');

export type OrderOutcome = 'confirmed' | 'rejected' | 'unknown';
