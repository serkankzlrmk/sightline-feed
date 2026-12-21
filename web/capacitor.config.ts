import type { CapacitorConfig } from '@capacitor/cli';

// Set CAP_SERVER_URL when syncing for local dev (e.g. http://192.168.1.17:5173)
// or production (e.g. https://feed.sightlinehumanitarian.com).
const serverUrl = process.env.CAP_SERVER_URL?.trim();

const config: CapacitorConfig = {
	appId: 'com.sightlinehumanitarian.feed',
	appName: 'Sightline Feed',
	webDir: 'capacitor-web',
	backgroundColor: '#f8f7f4',
	ios: {
		contentInset: 'automatic',
		backgroundColor: '#f8f7f4',
		allowsLinkPreview: false
	},
	android: {
		backgroundColor: '#f8f7f4',
		allowMixedContent: false
	},
	plugins: {
		SplashScreen: {
			launchAutoHide: true,
			launchShowDuration: 900,
			backgroundColor: '#f8f7f4',
			showSpinner: false
		},
		StatusBar: {
			style: 'LIGHT',
			backgroundColor: '#f8f7f4'
		}
	},
	...(serverUrl
		? {
				server: {
					url: serverUrl,
					// Show our own page, not the WebView's error, when the server can't be reached.
					errorPath: 'index.html',
					cleartext: serverUrl.startsWith('http://')
				}
			}
		: {})
};

export default config;
