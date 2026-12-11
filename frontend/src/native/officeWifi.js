import { Capacitor, registerPlugin } from '@capacitor/core'

export const OfficeWifi = registerPlugin('OfficeWifi')

export function isNativeAndroid() {
  return Capacitor.isNativePlatform() && Capacitor.getPlatform() === 'android'
}

export async function readOfficeWifi() {
  if (!isNativeAndroid()) return null
  const accessPoint = await OfficeWifi.getConnectedAccessPoint()
  if (!accessPoint?.ssid || !accessPoint?.bssid || !Number.isInteger(accessPoint.rssi)) return null
  return {
    ssid: accessPoint.ssid,
    bssid: accessPoint.bssid,
    rssi: accessPoint.rssi,
  }
}
