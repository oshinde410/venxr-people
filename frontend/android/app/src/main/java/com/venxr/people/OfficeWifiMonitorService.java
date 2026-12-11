package com.venxr.people;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.security.keystore.KeyPermanentlyInvalidatedException;
import android.text.TextUtils;
import android.util.Log;
import androidx.annotation.Nullable;
import org.json.JSONObject;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;

public class OfficeWifiMonitorService extends Service {
    private static final String TAG = "OfficeWifiMonitor";
    private static final String CHANNEL_ID = "office_wifi_monitor";
    private static final int NOTIFICATION_ID = 7321;
    private static volatile boolean running = false;
    private static volatile int currentSessionId = -1;
    private static volatile int currentIntervalMinutes = -1;

    private ScheduledExecutorService executor;
    private ScheduledFuture<?> samplingTask;
    private JSONObject config;

    static boolean isRunning() {
        return running;
    }

    static int getCurrentSessionId() {
        return currentSessionId;
    }

    static int getCurrentIntervalMinutes() {
        return currentIntervalMinutes;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
        executor = Executors.newSingleThreadScheduledExecutor();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        try {
            config = MonitorSessionStore.load(this);
            if (config == null) {
                stopSelf(startId);
                return START_NOT_STICKY;
            }
            currentSessionId = config.getInt("sessionId");
            currentIntervalMinutes = Math.max(2, config.getInt("intervalMinutes"));
            startAsForeground();
            running = true;
            if (samplingTask != null) samplingTask.cancel(false);
            long interval = currentIntervalMinutes;
            samplingTask = executor.scheduleAtFixedRate(this::sendSample, interval, interval, TimeUnit.MINUTES);
            return START_STICKY;
        } catch (Exception error) {
            Log.e(TAG, "Could not restore Wi-Fi monitor configuration.", error);
            stopMonitor();
            return START_NOT_STICKY;
        }
    }

    @Nullable
    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        super.onTaskRemoved(rootIntent);
    }

    @Override
    public void onDestroy() {
        running = false;
        currentSessionId = -1;
        currentIntervalMinutes = -1;
        if (samplingTask != null) samplingTask.cancel(false);
        if (executor != null) executor.shutdownNow();
        super.onDestroy();
    }

    private void startAsForeground() {
        Intent launch = getPackageManager().getLaunchIntentForPackage(getPackageName());
        PendingIntent pending = launch == null ? null : PendingIntent.getActivity(
            this, 0, launch, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );
        Notification.Builder builder = new Notification.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle("Office Wi-Fi checks are active")
            .setContentText("Monitoring stops when you check out.")
            .setOngoing(true)
            .setCategory(Notification.CATEGORY_SERVICE)
            .setOnlyAlertOnce(true);
        if (pending != null) builder.setContentIntent(pending);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(
                NOTIFICATION_ID,
                builder.build(),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE
            );
        } else {
            startForeground(NOTIFICATION_ID, builder.build());
        }
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationChannel channel = new NotificationChannel(
            CHANNEL_ID, "Office Wi-Fi attendance", NotificationManager.IMPORTANCE_LOW
        );
        channel.setDescription("Shows when consented office Wi-Fi attendance checks are active.");
        NotificationManager manager = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager != null) manager.createNotificationChannel(channel);
    }

    private void sendSample() {
        HttpURLConnection connection = null;
        try {
            JSONObject payload = new JSONObject();
            payload.put("position", JSONObject.NULL);
            payload.put("location_status", "UNAVAILABLE");
            JSONObject accessPoint = getCurrentAccessPoint();
            payload.put("wifi", accessPoint == null ? JSONObject.NULL : accessPoint);

            String base = config.getString("apiBaseUrl").replaceAll("/+$", "");
            URL url = new URL(base + "/attendance/location-monitor/background-wifi-sample");
            connection = (HttpURLConnection) url.openConnection();
            connection.setRequestMethod("POST");
            connection.setConnectTimeout(15000);
            connection.setReadTimeout(15000);
            connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setRequestProperty("Authorization", "Bearer " + config.getString("monitorToken"));
            byte[] body = payload.toString().getBytes(StandardCharsets.UTF_8);
            connection.setFixedLengthStreamingMode(body.length);
            try (OutputStream output = connection.getOutputStream()) {
                output.write(body);
            }
            int status = connection.getResponseCode();
            if (status == HttpURLConnection.HTTP_UNAUTHORIZED
                || status == HttpURLConnection.HTTP_FORBIDDEN
                || status == HttpURLConnection.HTTP_CONFLICT) {
                stopMonitor();
            } else if (status < 200 || status >= 300 && status != 429) {
                Log.w(TAG, "Wi-Fi sample was rejected by the server (HTTP " + status + ").");
            }
        } catch (Exception error) {
            if (error instanceof KeyPermanentlyInvalidatedException) {
                stopMonitor();
            } else {
                Log.w(TAG, "Wi-Fi sample could not reach the server.", error);
            }
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private JSONObject getCurrentAccessPoint() {
        try {
            ConnectivityManager connectivity = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
            Network active = connectivity == null ? null : connectivity.getActiveNetwork();
            NetworkCapabilities capabilities = active == null ? null : connectivity.getNetworkCapabilities(active);
            if (capabilities == null || !capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) return null;
            WifiInfo info = Build.VERSION.SDK_INT >= 29 && capabilities.getTransportInfo() instanceof WifiInfo
                ? (WifiInfo) capabilities.getTransportInfo()
                : legacyWifiInfo();
            if (info == null) return null;
            String ssid = cleanSsid(info.getSSID());
            String bssid = info.getBSSID();
            int rssi = info.getRssi();
            if (ssid == null || TextUtils.isEmpty(bssid) || "02:00:00:00:00:00".equalsIgnoreCase(bssid)
                || rssi < -100 || rssi > 0) return null;
            JSONObject accessPoint = new JSONObject();
            accessPoint.put("ssid", ssid);
            accessPoint.put("bssid", bssid);
            accessPoint.put("rssi", rssi);
            return accessPoint;
        } catch (SecurityException error) {
            Log.w(TAG, "Wi-Fi access point details are unavailable; the sample will be unknown.");
            return null;
        } catch (Exception error) {
            Log.w(TAG, "Could not read the connected Wi-Fi access point.", error);
            return null;
        }
    }

    private WifiInfo legacyWifiInfo() {
        WifiManager wifi = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        return wifi == null || !wifi.isWifiEnabled() ? null : wifi.getConnectionInfo();
    }

    private String cleanSsid(String ssid) {
        if (ssid == null || "<unknown ssid>".equalsIgnoreCase(ssid)) return null;
        if (ssid.length() >= 2 && ssid.startsWith("\"") && ssid.endsWith("\"")) {
            ssid = ssid.substring(1, ssid.length() - 1);
        }
        return ssid.isEmpty() ? null : ssid;
    }

    private void stopMonitor() {
        MonitorSessionStore.clear(this);
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }
}
