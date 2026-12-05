/** Preserve complete search words when a source listing exceeds the query limit. */
export function catalogRequest(name: string): string {
  const clean = name.replace(/[",;]/g, ' ').replace(/\s+/g, ' ').trim();
  const query = clean.length > 170 ? clean.slice(0, 171).replace(/\s+\S*$/, '') : clean;
  return '1 package of ' + query;
}
