# EZFacility Lap Lane Alerts for Home Assistant

Polls your facility's EZFacility Sessions schedule for lap lane openings and
exposes them as Home Assistant sensors, so you can build a notification
automation on top ("tell us when 2+ lanes are open Tuesday evening", etc).

This is an **unofficial, personal-use tool**. It reads the same public
schedule anyone can see at `https://YOURSUBDOMAIN.ezfacility.com/sessions`
without logging in. There are no credentials or cookies to manage, so
nothing expires.

Be a good citizen: keep the poll interval reasonable (5+ minutes — the
default is 10) so you're not hammering a small HOA's server.

## How it works

The Sessions page fills its calendar from `/Sessions/FilterResults`, a JSON
endpoint that answers anonymous requests. The integration polls it every N
minutes, keeps reservation types matching "Lap Lane", and computes open spots
(`classSize - currentClassSize`) per lane per time slot.

Two sensors are created:

- **`sensor.ezfacility_lap_lanes_lap_lane_openings`** — bookable lap-lane
  slots that haven't started yet in the lookahead window, with the list as
  the `upcoming_slots` attribute.
- **`sensor.ezfacility_lap_lanes_lap_lane_shared_openings`** — lane slots
  with room for your whole party **in the same lane** (party size defaults
  to 2: a lane with class size 2 and nobody booked yet), as the `slots`
  attribute. Two lanes with one spot each don't count.

Both carry a `booking_url` attribute pointing at the Sessions page.
Attributes list at most 40 slots.

The integration also fires an **`ezfacility_lanes_new_shared_openings`**
event whenever shared-lane slots appear that weren't there on the previous
poll — a newly published day (the portal publishes about 8 days out, one day
at a time) or a cancellation that frees a lane. Event data: `count`,
`party_size`, `booking_url`, and `slots` (up to 50). Nothing fires on the
first poll after a restart.

## Booking

Booking happens in your browser, not in Home Assistant. Notifications open
`booking_url`; your browser keeps you logged in to the portal, so you tap
the slot named in the notification and book it as usual.

EZFacility has no link that opens a specific session or date, so the page
opens on today's calendar and you navigate to the day from there.

## Setup

1. Install: in HACS, add this repo as a custom repository (type
   *Integration*), or copy `custom_components/ezfacility_lanes/` into your
   Home Assistant `config/custom_components/` folder. Restart Home Assistant.
2. Settings → Devices & Services → Add Integration → "EZFacility Lap Lanes".
   The portal URL defaults to `https://mtparkhoa.ezfacility.com`; the
   location is detected from the Sessions page (you're asked to pick one if
   there are several).
3. Optional — click Configure to adjust days ahead (default 14), people
   sharing one lane (default 2), the lap-lane name filter (default
   "Lap Lane"), and the poll interval (default 10 min, minimum 5).

## Example automation

Notify when new shared-lane openings appear, with a button that opens the
booking page:

```yaml
automation:
  - alias: "Notify: shared lap lane open"
    triggers:
      - trigger: event
        event_type: ezfacility_lanes_new_shared_openings
    actions:
      - action: notify.mobile_app_your_phone
        data:
          title: "Lap lane open for {{ trigger.event.data.party_size }}"
          message: >
            {% for s in trigger.event.data.slots[:4] %}{{ as_timestamp(s.start)
            | timestamp_custom('%a %-m/%-d %-I:%M %p') }} · {{ s.lane }}
            {% endfor %}{% if trigger.event.data.count > 4 %}+{{ trigger.event.data.count - 4 }} more{% endif %}
          data:
            url: "{{ trigger.event.data.booking_url }}"          # iOS tap
            clickAction: "{{ trigger.event.data.booking_url }}"  # Android tap
            tag: lap-lanes                                       # replace, don't stack
            actions:
              - action: URI
                title: "Book"
                uri: "{{ trigger.event.data.booking_url }}"
```

Each slot dict has `lane`, `start`, `end`, `class_size`, `spots_left` and
`bookable`, so you can add a template condition to limit alerts to certain
days or hours.

## Development

```bash
pip install pytest-homeassistant-custom-component
pytest
```

`tests/fixtures/filter_results.json` is a trimmed real response from the
portal.

## Notes & limitations

- **This isn't an official API.** EZFacility could change these endpoints
  without notice; if the sensors go unavailable, check whether the Sessions
  page's requests have changed shape (browser DevTools → Network →
  `FilterResults`).
- Times are interpreted in Home Assistant's time zone, which is right as
  long as the facility is local to your home.
