"use client";

import type { KeyboardEvent, ReactNode } from "react";
import { cn } from "@/lib/utils";

export type DataTableColumn<T> = {
  id: string;
  header: ReactNode;
  cell: (row: T) => ReactNode;
  className?: string;
};

/**
 * First list-screen table. Status stays in text. When onRowActivate is set, a row
 * is reachable with Tab and activates with Enter or Space.
 */
export function DataTable<T>({
  caption,
  columns,
  rows,
  rowKey,
  onRowActivate,
  rowLabel,
  empty,
}: {
  caption: string;
  columns: DataTableColumn<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowActivate?: (row: T) => void;
  rowLabel?: (row: T) => string;
  empty?: ReactNode;
}) {
  if (rows.length === 0) return empty ?? null;

  function activate(event: KeyboardEvent<HTMLTableRowElement>, row: T) {
    if (!onRowActivate) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onRowActivate(row);
    }
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-border">
      <table className="w-full min-w-[40rem] border-collapse text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-surface-muted text-muted">
          <tr>
            {columns.map((column) => (
              <th key={column.id} scope="col" className={cn("px-4 py-3 font-medium", column.className)}>
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              className={cn("border-t border-border", onRowActivate && "cursor-pointer hover:bg-surface-muted")}
              tabIndex={onRowActivate ? 0 : undefined}
              aria-label={onRowActivate && rowLabel ? rowLabel(row) : undefined}
              onClick={onRowActivate ? () => onRowActivate(row) : undefined}
              onKeyDown={onRowActivate ? (event) => activate(event, row) : undefined}
            >
              {columns.map((column) => (
                <td key={column.id} className={cn("px-4 py-3 align-top text-foreground", column.className)}>
                  {column.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
