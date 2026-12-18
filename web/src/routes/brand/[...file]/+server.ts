import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { BRAND_DIR } from '$app/env/private';
import type { RequestHandler } from './$types';

// The logo and icons are not part of the code (see .gitignore), so a server image is built
// without them and they are mounted in BRAND_DIR. Where they are built in (local builds),
// the static files answer first and this route never runs.
const TYPES: Record<string, string> = {
	png: 'image/png',
	webp: 'image/webp',
	svg: 'image/svg+xml',
	ico: 'image/x-icon'
};

export const GET: RequestHandler = async ({ params }) => {
	const match = /^(?:[a-z0-9-]+\/)?[a-z0-9-]+\.(png|webp|svg|ico)$/.exec(params.file);
	if (!BRAND_DIR || !match) return new Response('Not found', { status: 404 });
	try {
		const body = await readFile(join(BRAND_DIR, params.file));
		return new Response(body, {
			headers: {
				'content-type': TYPES[match[1]],
				'cache-control': 'public, max-age=86400',
				'x-content-type-options': 'nosniff'
			}
		});
	} catch {
		return new Response('Not found', { status: 404 });
	}
};
