"""Constants for the EZFacility Lap Lane integration."""

DOMAIN = "ezfacility_lanes"

CONF_BASE_URL = "base_url"
CONF_LOCATION_ID = "location_id"
CONF_LANE_FILTER = "lane_name_filter"
CONF_LOOKAHEAD_DAYS = "lookahead_days"
CONF_SCAN_INTERVAL_MINUTES = "scan_interval_minutes"
CONF_PARTY_SIZE = "party_size"

DEFAULT_BASE_URL = "https://mtparkhoa.ezfacility.com"
DEFAULT_LANE_FILTER = "Lap Lane"
# the portal publishes ~8 days out; look past that so newly released days show up
DEFAULT_LOOKAHEAD_DAYS = 14
DEFAULT_PARTY_SIZE = 2  # people sharing one lane
DEFAULT_SCAN_INTERVAL_MINUTES = 10
MIN_SCAN_INTERVAL_MINUTES = 5  # be polite to a small HOA server, don't go lower

MAX_SLOTS_IN_ATTRIBUTES = 40  # cap so the sensor attribute doesn't blow HA's size limit
MAX_SLOTS_IN_EVENT = 50  # a freshly published day has ~35 lane slots

# fired when shared-lane slots appear that weren't there on the previous poll
EVENT_NEW_SHARED_OPENINGS = f"{DOMAIN}_new_shared_openings"
