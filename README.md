# UAV RF Payload

Passive RF + avionics-bus capture payload for a UAV.

- **Compute:** Raspberry Pi 5 8 GB + NVMe SSD.
- **RF sense:** AD8317 broadband log detector via ADS1115, plus a HackRF / RTL-SDR for I/Q.
- **Avionics taps:** three passive (RX-only) UART taps — FC→C2, C2→FC, GPS.
- **Control:** fire-and-forget. The ground station uploads `mission.yaml`
  before takeoff; the payload executes it and writes everything to its SSD.
  No live control link.
- **Analysis:** all decoding / reporting happens on the GCS after landing.

## Docs

- `docs/architecture.md` — system overview + mermaid block diagram
- `docs/wiring.md` — Pi 5 pinout map and passive-tap wiring
- `docs/mission-protocol.md` — `mission.yaml` schema + on-disk session layout

## Source layout

```
payload/
  airborne/payloadd/      # runs on the Pi 5
    services/             # uart_tap, gps_tap, mavlink_tap, crsf_tap,
                          # rf_power, sdr_capture
    storage/              # session directory + manifest writer
    config.py             # mission.yaml schema (pydantic)
    clock.py              # monotonic + GPS UTC time source
    __main__.py           # entrypoint
  ground/
    mission/              # validator + example mission file
    ingest/               # post-flight rsync + manifest loader
    report/               # HTML report builder
ops/systemd/              # payloadd.service unit
```

## Quickstart (dev workstation)

```bash
pip install -e .[dev,decode]
payload-mission validate payload/ground/mission/example_mission.yaml
```

On the Pi:

```bash
pip install -e .[airborne,decode]
sudo cp ops/systemd/payloadd.service /etc/systemd/system/
sudo systemctl enable --now payloadd
```

## Status

This is a design baseline. Schemas, frame layouts, and module
interfaces are stable; hardware bring-up still needs bench validation on
the target Pi 5 + chosen SDR + chosen FC/C2 combination.
