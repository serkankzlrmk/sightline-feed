// Device-only state: a random id for anonymous likes, and which cards this device liked.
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
