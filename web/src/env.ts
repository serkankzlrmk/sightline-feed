import { defineEnvVars } from '@sveltejs/kit/env';

export const variables = defineEnvVars({
	FEED_API_URL: {
		description: 'Base URL of the Feed backend, used by server-side load functions.',
		schema: (value) => value || 'http://localhost:8000'
	},
	BRAND_DIR: {
		description:
			'Folder with the brand files (logo, icons) when they are mounted at run time rather than built in.',
		schema: (value) => value || ''
	}
});
