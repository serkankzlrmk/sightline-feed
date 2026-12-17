// Lightweight native Capacitor hooks (haptics and status bar). Safe no-ops on the web.
import { Capacitor } from '@capacitor/core';

export async function hapticTap() {
	if (!Capacitor.isNativePlatform()) return;
	try {
		const { Haptics, ImpactStyle } = await import('@capacitor/haptics');
		await Haptics.impact({ style: ImpactStyle.Light });
	} catch {
		// Ignore on unsupported devices.
	}
}

export async function syncStatusBar(deep: boolean) {
	if (!Capacitor.isNativePlatform()) return;
	try {
		const { StatusBar, Style } = await import('@capacitor/status-bar');
		// Style.Dark renders light text (for dark obsidian cards); Style.Light renders dark text.
		await StatusBar.setStyle({ style: deep ? Style.Dark : Style.Light });
	} catch {
		// Ignore on unsupported devices.
	}
}

// Share sheet: the native one in the app (the Android WebView has no navigator.share),
// the browser's where it exists. Returns false when neither is available.
export async function shareLink(title: string, url: string): Promise<boolean> {
	if (Capacitor.isNativePlatform()) {
		const { Share } = await import('@capacitor/share');
		await Share.share({ title, url });
		return true;
	}
	if (navigator.share) {
		await navigator.share({ title, url });
		return true;
	}
	return false;
}

export async function copyText(text: string): Promise<void> {
	if (Capacitor.isNativePlatform()) {
		const { Clipboard } = await import('@capacitor/clipboard');
		await Clipboard.write({ string: text });
		return;
	}
	await navigator.clipboard.writeText(text);
}
