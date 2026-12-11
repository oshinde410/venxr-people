# Install the mobile app

Venxr People is available as a PWA on Android and iOS, and as a Capacitor Android app. Office
check-in continues to support the existing four-point GPS geofence; the Android app can additionally
verify registered office Wi-Fi access points.

## Build the Android app

Prerequisites: Node.js 20+, Android Studio with its Android SDK, and a Java runtime (Android Studio's
bundled JBR is sufficient).

From PowerShell:

```powershell
Set-Location frontend
$env:VITE_API_BASE_URL = "https://<your-service>.onrender.com/api"
npm ci
npm run android:sync
.\android\gradlew.bat -p android assembleDebug
```

Set `VITE_API_BASE_URL` to the deployed HTTPS API origin plus `/api` before building. The value is
compiled into the Android web app; do not use a public IP or plain HTTP for production. The debug
APK is written to `frontend/android/app/build/outputs/apk/debug/app-debug.apk`. Open the project in
Android Studio or install this APK on a test device. Rebuild after changing the API URL.

In the app, HR or a Super-admin registers each office access point's exact SSID and BSSID and sets
the minimum RSSI threshold (default `-70 dBm`) under **Holidays & audit → Office Wi-Fi** or
**Offices & settings → Offices**. Add every access point/radio the office uses. The server verifies
the reported SSID, BSSID, and RSSI; GPS geofencing remains a fallback.

Employees must consent to office monitoring. On Android they must allow Wi-Fi/location access and
notifications. While an office session is active, an ongoing notification indicates that the
foreground service is running; checking out or withdrawing consent stops it. The web PWA continues
to sample only while visible.

Android can redact SSID/BSSID when permissions or Location are disabled. The service treats missing
data as unknown and retries; a weak signal or a non-authorized connected access point is outside.
Android may terminate the service after a force-stop, from its foreground-service task manager, or
under system resource pressure. It cannot guarantee continuous monitoring in those cases; reopen
the app to restart it.

Wi-Fi values originate on the employee device and are not cryptographically attested. A modified or
rooted client can spoof them. This is a practical attendance signal, not tamper-proof proof of
physical presence. Employee samples store only the attendance result and timestamp, not the
observed SSID, BSSID, RSSI, or periodic GPS coordinates; HR-managed access-point configuration is
stored so the server can perform the match.

## Android Chrome (PWA)

1. Open the deployed Venxr People URL.
2. Tap the browser menu.
3. Choose **Install app** or **Add to Home screen**.
4. Open Venxr People from the home screen.

## iPhone / iPad

1. Open the deployed URL in Safari.
2. Tap the Share button.
3. Choose **Add to Home Screen**.
4. Open the app from the home screen.

iOS 16.4 or later is recommended. Allow Location while using the app in Safari or iOS Settings.
