"""Constants for the EZFacility Lap Lane integration."""

DOMAIN = "ezfacility_lanes"

CONF_BASE_URL = "base_url"
CONF_COOKIE = "cookie"
CONF_CLIENT_ID = "client_id"
CONF_LOCATION_ID = "location_id"
CONF_LANE_FILTER = "lane_name_filter"
CONF_LOOKAHEAD_DAYS = "lookahead_days"

DEFAULT_LANE_FILTER = "Lap Lane"
DEFAULT_LOOKAHEAD_DAYS = 7
DEFAULT_SCAN_INTERVAL_MINUTES = 10
MIN_SCAN_INTERVAL_MINUTES = 5  # be polite to a small HOA server, don't go lower

MAX_SLOTS_IN_ATTRIBUTES = 40  # cap so the sensor attribute doesn't blow HA's size limit
