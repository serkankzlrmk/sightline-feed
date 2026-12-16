// Device-only state: a random id for anonymous likes and feedback, and what this device did.
// Nothing here identifies the person; clearing site data resets it.

const DEVICE_KEY = 'feed:device';
const LIKED_KEY = 'feed:liked';
const MAX_LIKED = 500;

export function deviceId(): string {
	let id = localStorage.getItem(DEVICE_KEY);
	if (!id) {
		id = crypto.randomUUID();
		localStorage.setItem(DEVICE_KEY, id);
	}
	return id;
}

function likedIds(): number[] {
	try {
		const ids: unknown = JSON.parse(localStorage.getItem(LIKED_KEY) ?? '[]');
		return Array.isArray(ids) ? ids.filter((x): x is number => Number.isInteger(x)) : [];
	} catch {
		return [];
	}
}

export function isLiked(cardId: number): boolean {
	return likedIds().includes(cardId);
}

export function rememberLike(cardId: number, liked: boolean): void {
	const ids = likedIds().filter((id) => id !== cardId);
	if (liked) ids.push(cardId);
	localStorage.setItem(LIKED_KEY, JSON.stringify(ids.slice(-MAX_LIKED)));
}

// When this device opened a card's report, and which key facts it already rated.
const OPENED_KEY = 'feed:opened';
const RATED_KEY = 'feed:rated';
const MAX_KEPT = 500;

function readMap(key: string): Record<string, number> {
	try {
		const value: unknown = JSON.parse(localStorage.getItem(key) ?? '{}');
		return value && typeof value === 'object' ? (value as Record<string, number>) : {};
	} catch {
		return {};
	}
}

function writeMap(key: string, map: Record<string, number>): void {
	const kept = Object.entries(map)
		.sort((a, b) => a[1] - b[1])
		.slice(-MAX_KEPT);
	localStorage.setItem(key, JSON.stringify(Object.fromEntries(kept)));
}

/** First time the report was opened on this device (ms), or null. */
export function openedAt(cardId: number): number | null {
	return readMap(OPENED_KEY)[cardId] ?? null;
}

export function rememberOpen(cardId: number): void {
	const map = readMap(OPENED_KEY);
	if (!map[cardId]) writeMap(OPENED_KEY, { ...map, [cardId]: Date.now() });
}

export function hasRated(cardId: number): boolean {
	return Boolean(readMap(RATED_KEY)[cardId]);
}

export function rememberRating(cardId: number): void {
	writeMap(RATED_KEY, { ...readMap(RATED_KEY), [cardId]: Date.now() });
}
