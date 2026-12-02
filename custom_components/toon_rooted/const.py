"""Constanten voor de Toon (geroot)-integratie."""

DOMAIN = "toon_rooted"
MANUFACTURER = "Eneco (geroot)"

CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_PORT = 80
DEFAULT_SCAN_INTERVAL = 10          # seconden: thermostaat en verbruik
SLOW_INTERVAL = 60                  # seconden: meterstanden, sensoren, temperaturen van de standen

# Standen (activeState / temperatureState van de Toon)
STATE_COMFORT, STATE_HOME, STATE_SLEEP, STATE_AWAY, STATE_HOLIDAY = 0, 1, 2, 3, 4
STATE_NAMES = {0: "Comfort", 1: "Thuis", 2: "Slapen", 3: "Weg", 4: "Vakantie"}

# programState van de Toon
PROG_MANUAL, PROG_BASE, PROG_TEMPOVERRIDE, PROG_PROGOVERRIDE = 0, 1, 2, 3
PROG_HOLIDAY, PROG_MANUALHOLIDAY, PROG_AWAYNOW, PROG_DAYOFF, PROG_LOCKEDBASE = 4, 5, 6, 7, 8

MIN_TEMP, MAX_TEMP, TEMP_STEP = 6.0, 30.0, 0.5

# Tellerstanden in de Toon (hcb_rrd, 5yrhours): elektriciteit in Wh, gas in liters
RRD_METERS = {
    "elec_quantity_nt": "Wh",
    "elec_quantity_lt": "Wh",
    "elec_quantity_nt_produ": "Wh",
    "elec_quantity_lt_produ": "Wh",
    "elec_solar_quantity": "Wh",
    "gas_quantity": "L",
}
