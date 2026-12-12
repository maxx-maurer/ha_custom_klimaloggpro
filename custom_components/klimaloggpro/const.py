"""Constants for the klimaloggpro integration."""

from datetime import timedelta

DOMAIN = "klimaloggpro"

MANUFACTURER = "TFA Dostmann"
MODEL = "KlimaLogg Pro"

# Channel 0 is the base station itself, channels 1-8 are the remote sensors.
CHANNELS = range(9)

CONF_TEMP = "sensor_{}temp"
CONF_HUMID = "sensor_{}humid"

# The driver refreshes its copy of the current data about every 10 seconds.
# Reading it every 30 seconds (as version 1.x did) is fresh enough and avoids
# passing on every flicker between two values (e.g. 23.1 / 23.2), which would
# trigger automations such as thermostat calibrations several times a minute.
UPDATE_INTERVAL = timedelta(seconds=30)

# Without new data from the station for this long, every entity is
# unavailable (the driver uses the same 5 minutes before it logs "no data").
STALE_AFTER = timedelta(minutes=5)

# Values the driver stores when a channel has no reading ("not present") or
# the reading is outside the sensor's factory limits.
TEMPERATURE_NOT_PRESENT = 81.1
TEMPERATURE_OUT_OF_RANGE = 136.0
HUMIDITY_NOT_PRESENT = 110.0
HUMIDITY_OUT_OF_RANGE = 121.0
