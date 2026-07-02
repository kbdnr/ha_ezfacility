# EZFacility Lap Lane Alerts for Home Assistant

Polls your gym's EZFacility self-service portal for lap lane openings and
exposes them as Home Assistant sensors, so you can build a notification
automation on top ("tell us when 2+ lanes are open Tuesday evening", etc).

This is an **unofficial, personal-use tool**. It reuses your own login
session to read the same publicly-per-your-account schedule data your
browser already shows you — it does not call any private admin APIs and
does not attempt to automate or bypass the login form's reCAPTCHA. Booking
is intentionally **not** implemented; this only reads and alerts.

Be a good citizen: keep the poll interval reasonable (5+ minutes — the
default is 10) so you're not hammering a small HOA gym's server.

## How it works

1. `tools/capture_session.py` opens a real browser window. **You** log in
   normally (typing your password, solving any CAPTCHA, checking
   "Remember Me"). The script then just reads the resulting cookies and a
   couple of IDs (`ClientId`, `LocationId`) it observes your browser
   sending — it never touches your password or the login form.
2. You paste the captured cookie + IDs into the Home Assistant
   integration's setup form.
3. The integration polls `/Sessions/FilterResults` (the same JSON endpoint
   the portal's own schedule page calls) every N minutes, filters for
   "Lap Lane" reservation types, and computes open spots
   (`classSize - currentClassSize`) per lane per time slot.
4. Two sensors are created:
   - **`sensor.lap_lane_openings`** — total bookable lap-lane slots in the
     lookahead window, with a full list of upcoming slots as an attribute.
   - **`sensor.lap_lane_multi_lane_openings`** — time slots where **2 or
     more lanes** are open at the same time (handy for you + your wife
     swimming together), with lane-by-lane detail.
   - **`binary_sensor.lap_lane_session_expired`** — turns on if your
     session cookie has gone stale, so you know to re-run the capture
     script.

## Setup

### 1. Install the integration

Copy `custom_components/ezfacility_lanes/` into your Home Assistant
`config/custom_components/` folder (or add this repo to HACS as a custom
repository), then restart Home Assistant.

### 2. Capture your session

On your own computer (not the HA host):

```bash
pip install playwright
playwright install chromium
python tools/capture_session.py https://mtparkhoa.ezfacility.com
```

Log in in the window that opens, click into the Sessions page once, then
press Enter in the terminal. Copy the printed Base URL / Cookie / Client
ID / Location ID.

### 3. Add the integration

Settings → Devices & Services → Add Integration → "EZFacility Lap Lanes",
and paste in the four values from step 2.

### 4. (Optional) Tune options

Click Configure on the integration to adjust:
- Days ahead to check (default 7)
- The text used to identify lap lane reservation types (default
  "Lap Lane" — matches "Lap Lane 1", "Lap Lane 2", etc. at your gym)
- Poll interval (default 10 min, minimum 5)

## Example automations

**Notify on any new lane opening with 2+ lanes open at once:**

```yaml
automation:
  - alias: "Notify: multiple lap lanes open"
    trigger:
      - platform: state
        entity_id: sensor.lap_lane_multi_lane_openings
    condition:
      - condition: template
        value_template: >
          {{ trigger.to_state.state | int(0) > trigger.from_state.state | int(0) }}
    action:
      - service: notify.mobile_app_your_phone
        data:
          title: "Lap lanes open!"
          message: >
            {% set slot = state_attr('sensor.lap_lane_multi_lane_openings', 'slots')[0] %}
            {{ slot.lanes_open }} lanes open {{ as_timestamp(slot.start) | timestamp_custom('%a %-I:%M %p') }}

  - alias: "Notify: session expired"
    trigger:
      - platform: state
        entity_id: binary_sensor.lap_lane_session_expired
        to: "on"
    action:
      - service: notify.mobile_app_your_phone
        data:
          title: "EZFacility session expired"
          message: "Re-run capture_session.py and update the integration's cookie."
```

You can build fancier logic (e.g. only weekday evenings, only if spots_left
>= 2 in a single lane so you can share one lane) directly off the
`upcoming_slots` / `slots` attributes using Jinja templates — each slot
dict has `lane`, `start`, `end`, `class_size`, `spots_left`, and `bookable`.

## Files

```
custom_components/ezfacility_lanes/   # the HA integration
tools/capture_session.py              # one-time/periodic cookie capture helper
```

## Notes & limitations

- **No auto-booking.** By design — you asked for alerts only, and booking
  would require deciding how to handle the same reCAPTCHA-protected flow
  plus package/payment selection. If you want to add it later, the
  captured HAR shows the relevant endpoints
  (`Sessions/GetReservationForBooking`, `Sessions/GetClientPackages`) —
  happy to help design that as a separate, explicit step with its own
  confirmation flow.
- **Session lifetime is unknown.** ASP.NET "Remember Me" cookies typically
  last anywhere from weeks to months, but your facility's exact
  configuration isn't something I can see from outside. If it expires
  faster than expected, tighten your re-capture routine accordingly.
- **This isn't an official API.** EZFacility could change these endpoints
  without notice; if the integration suddenly stops working, check
  whether the portal's requests have changed shape (same DevTools/HAR
  process as before) and I can help update the parser.
