# Energy Management Service

Use this service to store site demand and estimate how much the site could save by shifting EV charging and battery use to cheaper periods. A run combines readings from the site, asks for a dispatch plan, replays it and saves the comparison.

## Run locally

Use Python 3.12 or newer and a shell such as Bash or Zsh. Django and Django REST Framework serve the API. You can start the server, check its health and run tests with the other services stopped. See [requirements.txt](requirements.txt) for package versions.

```bash
git clone https://github.com/rishitank1805/energy-management-service.git
cd energy-management-service
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

On later starts, activate the environment and run `python manage.py runserver` from the repository directory. The default port is `8005`. In a second terminal, try `GET /health/` without a token.

```bash
BASE=http://127.0.0.1:8005
curl -sS "$BASE/health/"
```

```json
{"service": "energy-management"}
```

## Site access

Run [Fleet](https://github.com/rishitank1805/fleet-service#readme) on port 8000. Follow its README to register, get an access token and create a site. If Fleet runs elsewhere, set `FLEET_URL` before starting this service. Any member can read records. Only an `admin` or `operator` can write them.

In the terminal where you set `BASE`, replace both values with your own.

```bash
TOKEN='your-access-token'
SITE_ID='8351a63f-a269-4549-adbe-59dc43a349fb'
```

## Site records

Send an ISO 8601 timestamp with a time zone on a quarter-hour boundary. The site comes from the URL. Each combination of site and timestamp must be unique.

### Add a demand reading

`POST /sites/{site}/records/`

Use `load_kw` for site demand before solar generation, scheduled EV charging and battery dispatch. The example starts with 8 kW of demand, or 2 kWh over 15 minutes.

```bash
curl -sS "$BASE/sites/$SITE_ID/records/" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  --data-binary @- <<'JSON'
{
  "timestamp": "2026-06-01T12:00:00Z",
  "load_kw": 8
}
JSON
```

**201 Created**

```json
{
  "id": "cf59dc56-f8b0-4740-a498-124d03080ad9",
  "site": "8351a63f-a269-4549-adbe-59dc43a349fb",
  "timestamp": "2026-06-01T07:00:00-05:00",
  "load_kw": 8.0
}
```

Demand must be nonnegative. Keep the original load separate from the solar and charging records so the calculation counts each contribution once.

### Read the site’s records

`GET /sites/{site}/records/`

Results are ordered by timestamp, then ID. An empty site returns `[]`. The example response shows `07:00-05:00`, the same instant as `12:00Z`.

```bash
curl -sS "$BASE/sites/$SITE_ID/records/" \
  -H "Authorization: Bearer $TOKEN"
```

**200 OK**

```json
[
  {
    "id": "cf59dc56-f8b0-4740-a498-124d03080ad9",
    "site": "8351a63f-a269-4549-adbe-59dc43a349fb",
    "timestamp": "2026-06-01T07:00:00-05:00",
    "load_kw": 8.0
  }
]
```

### Common errors

A timestamp such as `2026-06-01T12:01:00Z` returns **400 Bad Request**.

```json
{"non_field_errors": ["Use quarter-hour intervals"]}
```

For `403`, check the token and your role on this site. If you see `503` while reading records, check that Fleet is reachable at `FLEET_URL`.

## Compare two charging schedules

You can store demand and read saved runs with only Fleet and this service running. Creating a run also calls the six services below. Start each in its own terminal using its README. The URL settings go on Energy Management if you change any ports.

| Service | Default URL | Override | What it supplies |
| --- | --- | --- | --- |
| [PV](https://github.com/rishitank1805/pv-service#readme) | `http://127.0.0.1:8001` | `PV_URL` | Generation summed across panels |
| [Battery](https://github.com/rishitank1805/battery-service#readme) | `http://127.0.0.1:8002` | `BATTERY_URL` | Battery state at the start |
| [Smart Charging](https://github.com/rishitank1805/smart-charging-service#readme) | `http://127.0.0.1:8003` | `SMART_CHARGING_URL` | Sessions in the window, possibly an empty list |
| [Energy Market](https://github.com/rishitank1805/energy-market-service#readme) | `http://127.0.0.1:8004` | `ENERGY_MARKET_URL` | Import and export prices |
| [Optimization](https://github.com/rishitank1805/optimization-service#readme) | `http://127.0.0.1:8006` | `OPTIMIZATION_URL` | Battery and vehicle schedules |
| [Simulation](https://github.com/rishitank1805/simulation-service#readme) | `http://127.0.0.1:8007` | `SIMULATION_URL` | Cost comparison and traces |

Forecasting runs separately. This workflow reads the demand you stored here.

### Prepare the half-hour example

Use the same site and token for every service. Start with the 12:00 UTC demand record above. The first POST example in each of the PV, Battery, Smart Charging and Energy Market READMEs supplies the matching input for June 1, 2026. Submit each once. Then add these three records for 12:15 UTC using the default ports.

```bash
curl -sS "http://127.0.0.1:8005/sites/$SITE_ID/records/" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"timestamp": "2026-06-01T12:15:00Z", "load_kw": 8}'

curl -sS "http://127.0.0.1:8001/sites/$SITE_ID/records/" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"timestamp": "2026-06-01T12:15:00Z", "panel": "roof", "generation_kw": 2}'

curl -sS "http://127.0.0.1:8004/sites/$SITE_ID/records/" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"timestamp": "2026-06-01T12:15:00Z", "import_eur_kwh": 0.1, "export_eur_kwh": 0.05}'
```

Every interval needs demand, a PV reading and both prices. One battery snapshot at the start is enough. Any charging session that overlaps the window must fit entirely inside it.

### Create a run

`POST /sites/{site}/runs/`

Choose 1 to 192 consecutive 15-minute slots. These two slots cover noon through 12:30 UTC. Keep `BASE` set to this service on port 8005.

```bash
curl -sS "$BASE/sites/$SITE_ID/runs/" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  --data-binary @- <<'JSON'
{
  "start": "2026-06-01T12:00:00Z",
  "slots": 2
}
JSON
```

**201 Created** (excerpt)

```json
{
  "baseline": {
    "cost_eur": 1.15
  },
  "optimized": {
    "cost_eur": 0.55
  },
  "savings_eur": 0.6,
  "scenario": {
    "plan": {
      "battery_kw": [
        -4.0,
        4.0
      ],
      "ev_kw": [
        [
          0.0,
          4.0
        ]
      ]
    }
  },
  "id": 1
}
```

The cheaper second interval brings the bill down by €0.60. The full response includes a `trace` for each schedule and the input `rows`, `battery` and `jobs` under `scenario`.

### Read recent runs

`GET /sites/{site}/runs/`

The latest 20 runs appear newest first. Each item wraps the calculation in `result` and includes the site, run ID and creation time.

```bash
curl -sS "$BASE/sites/$SITE_ID/runs/" \
  -H "Authorization: Bearer $TOKEN"
```

**200 OK** (excerpt)

```json
[
  {
    "id": 1,
    "site": "8351a63f-a269-4549-adbe-59dc43a349fb",
    "created": "2026-12-28T07:41:46.432882Z",
    "result": {
      "savings_eur": 0.6
    }
  }
]
```

A `400` mentioning a missing interval usually means one of the three time series has a gap. If a run returns `503`, check the named service and its URL. The run is saved only after simulation succeeds.

## Local configuration and tests

SQLite stores local data in `local.sqlite3`. For PostgreSQL, set `DB_HOST` and `DB_PASSWORD` before migrating and starting the server. The [database settings](config/settings.py) expect a database and user both named `energy`. Give each service its own database instance when using those defaults.

Run the tests from the repository directory with the virtual environment active. No other server needs to be running.

```bash
python manage.py test
```

See [routes](config/urls.py), [request validation](api/serializers.py) and [service defaults](api/constants.py), plus the [run workflow](api/services.py).
