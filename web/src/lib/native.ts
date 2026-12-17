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
