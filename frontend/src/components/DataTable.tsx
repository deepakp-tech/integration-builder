import type { ReactNode } from 'react';

import { Skeleton } from './Skeleton';

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  numeric?: boolean;
}

interface Props<T> {
  caption: string;
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  loading?: boolean;
  empty?: ReactNode;
}

export function DataTable<T>({ caption, columns, rows, rowKey, loading, empty }: Props<T>) {
  if (!loading && rows.length === 0) return <>{empty}</>;
  return (
    <table className="table" aria-busy={loading || undefined}>
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c.key} scope="col" className={c.numeric ? '!text-right' : undefined}>{c.header}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {loading
          ? [0, 1, 2].map((i) => (
              <tr key={i}>
                {columns.map((c) => (
                  <td key={c.key}><Skeleton className="h-3.5 w-24" /></td>
                ))}
              </tr>
            ))
          : rows.map((row) => (
              <tr key={rowKey(row)}>
                {columns.map((c) => (
                  <td key={c.key} className={c.numeric ? 'num text-right' : undefined}>{c.render(row)}</td>
                ))}
              </tr>
            ))}
      </tbody>
    </table>
  );
}
