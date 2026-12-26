#!/bin/bash
# Start the Action 3 RTMP stream manually via BLE (without the web page).
# Usage: RTMP_URL=rtmp://<pi-lan-ip>:1935/action3 OSMO_DEVICE=<ble-addr> ./start-manual.sh
# The stream keeps running after this script is interrupted with Ctrl-C only if
# osmo-live is killed without its stop handler; a normal Ctrl-C stops the stream.
set -eu
OSMO_DIR="${OSMO_DIR:-$HOME/osmo-live-trial}"
RTMP_URL="${RTMP_URL:-rtmp://192.168.1.10:1935/action3}"
SSID=$(sed -n 1p "$OSMO_DIR/wifi.txt")
PASS=$(sed -n 2p "$OSMO_DIR/wifi.txt")
ARGS=()
if [ -n "${OSMO_DEVICE:-}" ]; then
  ARGS+=(-device "$OSMO_DEVICE")
fi
exec "$OSMO_DIR/osmo-live" "${ARGS[@]}" \
  -ssid "$SSID" -password "$PASS" \
  -rtmp "$RTMP_URL" \
  -res "${OSMO_RES:-720}" -fps "${OSMO_FPS:-30}" -bitrate "${OSMO_BITRATE:-4000}"
