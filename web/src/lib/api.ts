// Talks to the Feed backend. Used from server-side load functions, so the
// browser never needs to know the backend address.

export type SourceStatus =
	{ ok: true; reports: number; newest_report: string | null } | { ok: false; error: string };

export type Health = { status: 'ok' | 'degraded'; source: SourceStatus };

export async function getHealth(fetchFn: typeof fetch, baseUrl: string): Promise<Health | null> {
	try {
		const res = await fetchFn(`${baseUrl}/health`);
		if (!res.ok) return null;
		return (await res.json()) as Health;
	} catch {
		return null;
	}
}
