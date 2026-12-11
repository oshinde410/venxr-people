package com.venxr.people;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.location.LocationManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

@CapacitorPlugin(
    name = "OfficeWifi",
    permissions = {
        @Permission(
            alias = "wifi",
            strings = {
                Manifest.permission.ACCESS_FINE_LOCATION,
                Manifest.permission.NEARBY_WIFI_DEVICES
            }
        ),
        @Permission(
            alias = "notifications",
            strings = { Manifest.permission.POST_NOTIFICATIONS }
        )
    }
)
public class OfficeWifiPlugin extends Plugin {

    @PluginMethod
    public void getConnectedAccessPoint(PluginCall call) {
        if (getPermissionState("wifi") != PermissionState.GRANTED) {
            requestPermissionForAlias("wifi", call, "readAccessPointPermissionResult");
            return;
        }
        resolveAccessPoint(call);
    }

    @PermissionCallback
    private void readAccessPointPermissionResult(PluginCall call) {
        if (getPermissionState("wifi") != PermissionState.GRANTED) {
            call.reject("Allow Wi-Fi and location permissions to read the connected office network.");
            return;
        }
        resolveAccessPoint(call);
    }

    @PluginMethod
    public void getMonitorStatus(PluginCall call) {
        JSObject result = new JSObject();
        result.put("running", OfficeWifiMonitorService.isRunning());
        result.put("sessionId", OfficeWifiMonitorService.getCurrentSessionId());
        result.put("intervalMinutes", OfficeWifiMonitorService.getCurrentIntervalMinutes());
        call.resolve(result);
    }

    @PluginMethod
    public void startMonitoring(PluginCall call) {
        if (getPermissionState("wifi") != PermissionState.GRANTED) {
            requestPermissionForAlias("wifi", call, "startMonitorPermissionResult");
            return;
        }
        requestNotificationPermissionOrStart(call);
    }

    @PermissionCallback
    private void startMonitorPermissionResult(PluginCall call) {
        if (getPermissionState("wifi") != PermissionState.GRANTED) {
            call.reject("Allow Wi-Fi and location permissions to enable background office checks.");
            return;
        }
        requestNotificationPermissionOrStart(call);
    }

    @PermissionCallback
    private void notificationPermissionResult(PluginCall call) {
        if (Build.VERSION.SDK_INT >= 33 && getPermissionState("notifications") != PermissionState.GRANTED) {
            call.reject("Allow notifications so Android can show the ongoing office Wi-Fi monitor.");
            return;
        }
        startMonitorService(call);
    }

    @PluginMethod
    public void stopMonitoring(PluginCall call) {
        MonitorSessionStore.clear(getContext());
        getContext().stopService(new Intent(getContext(), OfficeWifiMonitorService.class));
        call.resolve();
    }

    private void requestNotificationPermissionOrStart(PluginCall call) {
        if (Build.VERSION.SDK_INT >= 33 && getPermissionState("notifications") != PermissionState.GRANTED) {
            requestPermissionForAlias("notifications", call, "notificationPermissionResult");
            return;
        }
        startMonitorService(call);
    }

    private void startMonitorService(PluginCall call) {
        String apiBaseUrl = call.getString("apiBaseUrl");
        String monitorToken = call.getString("monitorToken");
        Integer sessionId = call.getInt("sessionId");
        Integer intervalMinutes = call.getInt("intervalMinutes");
        if (apiBaseUrl == null || monitorToken == null || sessionId == null || intervalMinutes == null
            || intervalMinutes < 2 || intervalMinutes > 30) {
            call.reject("A valid API URL, monitor token, session, and sampling interval are required.");
            return;
        }
        if (!isSecureApiUrl(apiBaseUrl)) {
            call.reject("Set VITE_API_BASE_URL to your HTTPS API URL before building the Android app.");
            return;
        }
        try {
            MonitorSessionStore.save(getContext(), apiBaseUrl, monitorToken, sessionId, intervalMinutes);
            Intent service = new Intent(getContext(), OfficeWifiMonitorService.class);
            if (Build.VERSION.SDK_INT >= 26) {
                getContext().startForegroundService(service);
            } else {
                getContext().startService(service);
            }
            JSObject result = new JSObject();
            result.put("running", true);
            result.put("sessionId", sessionId);
            call.resolve(result);
        } catch (Exception error) {
            call.reject("Could not start the office Wi-Fi foreground service.", error);
        }
    }

    private boolean isSecureApiUrl(String value) {
        Uri uri = Uri.parse(value);
        if ("https".equalsIgnoreCase(uri.getScheme())) return true;
        String host = uri.getHost();
        return "http".equalsIgnoreCase(uri.getScheme())
            && ("localhost".equals(host) || "127.0.0.1".equals(host) || "10.0.2.2".equals(host));
    }

    private void resolveAccessPoint(PluginCall call) {
        try {
            if (!isLocationEnabled()) {
                call.reject("Turn on device Location so Android can reveal the connected Wi-Fi network.");
                return;
            }
            WifiInfo info = getConnectedWifiInfo();
            if (info == null) {
                call.resolve(new JSObject());
                return;
            }
            String ssid = cleanSsid(info.getSSID());
            String bssid = info.getBSSID();
            int rssi = info.getRssi();
            if (ssid == null || bssid == null || "02:00:00:00:00:00".equalsIgnoreCase(bssid)
                || rssi < -100 || rssi > 0) {
                call.resolve(new JSObject());
                return;
            }
            JSObject result = new JSObject();
            result.put("ssid", ssid);
            result.put("bssid", bssid);
            result.put("rssi", rssi);
            call.resolve(result);
        } catch (SecurityException error) {
            call.reject("Android did not provide Wi-Fi details. Check Wi-Fi and location permissions.", error);
        }
    }

    private boolean isLocationEnabled() {
        LocationManager manager = (LocationManager) getContext().getSystemService(Context.LOCATION_SERVICE);
        if (manager == null) return false;
        if (Build.VERSION.SDK_INT >= 28) return manager.isLocationEnabled();
        return manager.isProviderEnabled(LocationManager.GPS_PROVIDER)
            || manager.isProviderEnabled(LocationManager.NETWORK_PROVIDER);
    }

    private WifiInfo getConnectedWifiInfo() {
        ConnectivityManager connectivity = (ConnectivityManager) getContext()
            .getSystemService(Context.CONNECTIVITY_SERVICE);
        if (connectivity != null) {
            Network network = connectivity.getActiveNetwork();
            NetworkCapabilities capabilities = network == null ? null : connectivity.getNetworkCapabilities(network);
            if (capabilities == null || !capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) return null;
            if (Build.VERSION.SDK_INT >= 29 && capabilities.getTransportInfo() instanceof WifiInfo) {
                return (WifiInfo) capabilities.getTransportInfo();
            }
        }
        WifiManager wifi = (WifiManager) getContext().getApplicationContext()
            .getSystemService(Context.WIFI_SERVICE);
        if (wifi == null || !wifi.isWifiEnabled()) return null;
        return wifi.getConnectionInfo();
    }

    private String cleanSsid(String ssid) {
        if (ssid == null || "<unknown ssid>".equalsIgnoreCase(ssid)) return null;
        String cleaned = ssid;
        if (cleaned.length() >= 2 && cleaned.startsWith("\"") && cleaned.endsWith("\"")) {
            cleaned = cleaned.substring(1, cleaned.length() - 1);
        }
        return cleaned.isEmpty() ? null : cleaned;
    }
}
