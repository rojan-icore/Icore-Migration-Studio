/**
 * Dry run through iCoreOS's own import code: read + map a package, no database, no data key.
 *
 *   cd <icoreos>/packages/backend && ../../node_modules/.bin/tsx <this file> <package> [<reference package>]
 *
 * Prints JSON: whether iCoreOS accepted the package (its file:line errors if not, never values),
 * the importer's counts, and, with a reference package, per table how many stored records differ
 * from the reference's and in which fields. Records are matched by source id.
 */
import { join, resolve } from 'node:path';

const LIB = resolve(process.cwd(), 'src/lib/standardImport');

async function main() {
  const { readStandardPackage, StandardPackageInvalidError } = await import(join(LIB, 'readPackage.ts'));
  const { mapStandardPackage } = await import(join(LIB, 'mapPackage.ts'));

  const map = (dir: string) => {
    let n = 0;
    return mapStandardPackage(readStandardPackage(dir), { tenantId: 'tnt_dry_run', now: new Date('2026-01-01T00:00:00Z'),
      id: (p: string) => `${p}_${++n}`, encrypt: null, scrub: (s: string) => s }) as Record<string, unknown>;
  };
  // Generated ids differ between runs: name every record by its source id instead.
  const keyed = (m: Record<string, unknown>) => {
    const names = new Map<string, string>();
    for (const [table, rows] of Object.entries(m)) if (Array.isArray(rows))
      for (const r of rows as Record<string, unknown>[]) if (r && typeof r === 'object' && typeof r.id === 'string')
        names.set(r.id, String(r.sourceId ?? r.name ?? `${table}#`));
    const swap = (v: unknown): unknown => typeof v === 'string' && names.has(v) ? `->${names.get(v)}` :
      v instanceof Date ? v.toISOString() : Array.isArray(v) ? v.map(swap) : v && typeof v === 'object' ?
      Object.fromEntries(Object.entries(v).map(([k, x]) => [k, swap(x)])) : v;
    const out: Record<string, Map<string, Record<string, unknown>>> = {};
    for (const [table, rows] of Object.entries(m)) {
      if (!Array.isArray(rows) || !rows.length || typeof rows[0] !== 'object') continue;
      const byKey = new Map<string, Record<string, unknown>>();
      (rows as Record<string, unknown>[]).forEach((r, i) => {
        const s = swap(r) as Record<string, unknown>;
        const key = String(s.sourceId ?? s.id ?? i);
        byKey.set(byKey.has(key) ? `${key}#${i}` : key, s);
      });
      out[table] = byKey;
    }
    return out;
  };

  const [dir, refDir] = process.argv.slice(2);
  let mapped: Record<string, unknown>;
  try {
    mapped = map(dir);
  } catch (error) {
    if (!(error instanceof StandardPackageInvalidError)) throw error;
    const errors = (error as { errors: string[] }).errors;
    console.log(JSON.stringify({ accepted: false, errorCount: errors.length, errors: errors.slice(0, 50) }, null, 1));
    return;
  }
  const result: Record<string, unknown> = { accepted: true, counts: mapped.counts };
  if (refDir) {
    const [ours, ref] = [keyed(mapped), keyed(map(refDir))];
    const tables: Record<string, unknown> = {};
    for (const table of new Set([...Object.keys(ours), ...Object.keys(ref)])) {
      const a = ours[table] ?? new Map(), b = ref[table] ?? new Map();
      const fields: Record<string, number> = {};
      for (const [k, rb] of b) {
        const ra = a.get(k);
        if (!ra) continue;
        for (const f of new Set([...Object.keys(ra), ...Object.keys(rb)]))
          if (JSON.stringify(ra[f] ?? null) !== JSON.stringify(rb[f] ?? null)) fields[f] = (fields[f] ?? 0) + 1;
      }
      const onlyOurs = [...a.keys()].filter(k => !b.has(k)).length, onlyRef = [...b.keys()].filter(k => !a.has(k)).length;
      if (onlyOurs || onlyRef || Object.keys(fields).length) tables[table] = { rows: a.size, refRows: b.size, onlyOurs, onlyRef, fields };
    }
    result.differences = tables;
  }
  console.log(JSON.stringify(result, null, 1));
}

main().catch(error => { console.error(error); process.exit(1); });
