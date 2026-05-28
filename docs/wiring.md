# Wiring & Pi 5 Pinout Map

All values are for the target build: **Raspberry Pi 5 8 GB**, Bookworm, with
NVMe HAT on the PCIe FFC and SDR on a USB 3 port.

## Pi 5 40-pin header allocation

```
                                    3.3V  (1) (2)  5V
       I2C1 SDA (ADS1115)   GPIO2   (3) (4)  5V
       I2C1 SCL (ADS1115)   GPIO3   (5) (6)  GND
                            GPIO4   (7) (8)  GPIO14   UART0 TX  (console, unused)
                            GND     (9) (10) GPIO15   UART0 RX  (console, unused)
                            GPIO17  (11)(12) GPIO18   PPS in    <- GPS PPS
                            GPIO27  (13)(14) GND
                            GPIO22  (15)(16) GPIO23   LED: boot OK
                            3.3V    (17)(18) GPIO24   LED: capture active
       UART4 TX (unused)    GPIO14R (19)(20) GND
       UART4 RX (GPS tap)   GPIO13  (21)(22) GPIO25   LED: fault
       UART3 TX (unused)    GPIO10  (23)(24) GPIO8    UART3 TX (unused)
                            GND     (25)(26) GPIO7
                            ID_SD   (27)(28) ID_SC
       UART3 RX (C2->FC)    GPIO9   (29)(30) GND      <- via dtoverlay=uart3
       UART2 RX (FC->C2)    GPIO5   (31)(32) GPIO12   UART4 TX (unused)
       UART2 TX (unused)    GPIO6   (33)(34) GND
                            GPIO13L (35)(36) GPIO16
                            GPIO19  (37)(38) GPIO20
                            GND     (39)(40) GPIO21
```

> Pins labelled "unused TX" are **disabled** in `config.txt` by clearing the TX
> direction in the overlay so they cannot drive an external bus even if a
> userspace process accidentally writes to the port.

### `/boot/firmware/config.txt`

```ini
# Free UART0 console for serial debug only; do not use for taps
enable_uart=1

# Tap UARTs (RX-only, see overlays/)
dtoverlay=uart2          # GPIO 4 TX (disabled), GPIO 5 RX
dtoverlay=uart3          # GPIO 8 TX (disabled), GPIO 9 RX
dtoverlay=uart4          # GPIO 12 TX (disabled), GPIO 13 RX

# GPS PPS
dtoverlay=pps-gpio,gpiopin=18

# I2C1 for ADS1115 / OLED
dtparam=i2c_arm=on,i2c_arm_baudrate=400000

# NVMe HAT
dtparam=pciex1
dtparam=pciex1_gen=3
```

After boot the tap devices appear as:

| Device          | Bus      | Purpose              |
|-----------------|----------|----------------------|
| `/dev/ttyAMA2`  | UART2    | FC → C2 tap          |
| `/dev/ttyAMA3`  | UART3    | C2 → FC tap          |
| `/dev/ttyAMA4`  | UART4    | GPS NMEA/UBX tap     |
| `/dev/i2c-1`    | I2C1     | ADS1115, OLED        |
| `/dev/pps0`     | gpio18   | GPS 1 PPS            |

## Passive UART tap topology

Each tap is **RX-only** on the Pi. The Pi never sources current onto the source
line. A 1 kΩ series resistor adds a second layer of fault tolerance, and a level
shifter is mandatory whenever the source is 5 V logic.

### 3.3 V source (most modern F4/F7/H7 flight controllers, u-blox GPS)

```
   FC.UART_TX o------ 1 kΩ ------+------> Pi GPIO_RX
                                 |
                              (no other
                               load — high-Z)
```

### 5 V source (older FCs, SiK telemetry radio @ 5 V, some GPS modules)

```
   src.TX (5V) o-- 1 kΩ --+-->[ TXS0108E ch1 A ]   [ TXS0108E ch1 B ]----> Pi GPIO_RX
                          |          |                     |
                       5V VccA -----+                  3V3 VccB ---- 3.3 V
                                                           |
                                                          GND -- common -- GND
```

> A bare resistive divider works for low baud (≤57 600 bd) but the TXS0108E or
> equivalent auto-direction shifter keeps edges clean at 420 kbaud CRSF/ELRS.

### Common ground

Pi `GND` (any of pins 6/9/14/20/25/30/34/39) must tie to FC ground and to the
log-detector / SDR ground star. Single-point star ground at the payload tray.

## RF power chain

```
   Antenna --[SMA]--> AD8317 RFIN                              ADS1115
                          |                                       |
                          +-- VOUT (≈ 0..1.95 V) ---+-------- AIN0 (single-ended)
                                                    |          AIN1, AIN2, AIN3 (free)
                                                    |
                                                  100 nF
                                                    |
                                                   GND

   ADS1115:  VDD  -> 3.3 V
             GND  -> common ground
             SDA  -> Pi GPIO2  (I2C1)
             SCL  -> Pi GPIO3  (I2C1)
             ADDR -> GND       (I2C address 0x48)
             ALRT -> nc
```

Calibration (one-time, on bench with calibrated source):

1. Inject a known CW tone at, e.g., −60 dBm.
2. Read raw ADS1115 mV.
3. Repeat at 5–10 dB steps across the detector's useful range.
4. Fit a line: `dBm = slope_mv_per_db * mV + intercept_dbm` and put the result
   in the mission file under `rf_power.detector`.

## SDR

USB 3 cable, ferrite choke at each end, short as practical. Mount the SDR with
its case grounded to the payload chassis. Antenna via SMA pigtail to a
chassis-mounted SMA bulkhead.

## Power budget (cruise)

| Item                    | Typical |  Peak   |
|-------------------------|---------|---------|
| Pi 5 8 GB + NVMe        |  6.5 W  | 12.0 W  |
| HackRF One (RX only)    |  2.0 W  |  2.5 W  |
| ADS1115 + AD8317        |  0.4 W  |  0.5 W  |
| LEDs + OLED             |  0.2 W  |  0.3 W  |
| **Total payload**       | **9.1 W** | **15.3 W** |

5 V / 5 A BEC sized for ≥ 25 W is the recommended minimum, with a 10 000 µF
bulk cap at the Pi USB-C input to absorb NVMe write transients.
