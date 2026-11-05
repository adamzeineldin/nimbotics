"use client";

import { useState } from "react";
import { revokeToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/format";
import type { ApiToken } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { ErrorNote } from "./ui";

/** The computers connected to this account (DECISIONS.md D107). Disconnecting here stops one sharing at once. */
export function ConnectedComputers() {
  const { user } = useAuth();
  const tokens = useApi<ApiToken[]>(user ? "/api/tokens" : null);
  const [error, setError] = useState<string | null>(null);
  if (!user) return <p>Sign in to see the computers connected to your account.</p>;
  if (tokens.error) return <ErrorNote message={tokens.error} />;
  if (!tokens.data) return null;
  if (tokens.data.length === 0) return <p>No computers are connected to your account.</p>;
  async function revoke(id: string) {
    setError(null);
    try {
      await revokeToken(id);
      tokens.reload();
    } catch (e) {
      setError((e as Error).message.replace(/^\d+: /, ""));
    }
  }
  return (
    <div className="space-y-2">
      {error && <ErrorNote message={error} />}
      <ul className="space-y-2" aria-label="Connected computers">
        {tokens.data.map((t) => (
          <li key={t.token_id} className="flex items-center justify-between gap-3 rounded-[var(--radius)] border border-line px-3 py-2 text-sm">
            <span className="min-w-0 truncate">
              {t.name} <span className="text-xs text-ink-3">· {t.last_used_at ? `last used ${fmtDate(t.last_used_at)}` : `added ${fmtDate(t.created_at)}`}</span>
            </span>
            <button type="button" onClick={() => void revoke(t.token_id)} className="pill shrink-0 text-xs">Disconnect</button>
          </li>
        ))}
      </ul>
    </div>
  );
}
