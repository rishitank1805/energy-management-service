# Energy Management Service

Energy Management records how much power a site uses and estimates how much money it could save by changing when it charges vehicles and uses its battery.

Choose a start time and a number of 15-minute intervals. The service combines the site’s demand with solar readings, electricity prices, battery limits and vehicle charging needs. It asks Optimization for a schedule, then asks Simulation to compare that schedule with charging every vehicle on arrival. It saves both costs and the estimated savings so you can review them later.

## Local setup

You’ll need Git, Python 3.12 or newer and a terminal running Bash or Zsh. The default setup uses SQLite. Kafka is optional and off by default.

### 1. Get the code

If you already have the repository, open its directory and skip to step 2.

```bash
git clone https://github.com/rishitank1805/energy-management-service.git
cd energy-management-service
```

### 2. Install the dependencies and set up the database

Django and Django REST Framework serve the API. The packages are listed in [requirements.txt](requirements.txt).

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
```

### 3. Start the server

Run this from the repository directory each time you want to start the service.

```bash
source .venv/bin/activate
python manage.py runserver
```

### 4. Check that it’s running

Leave the server running and open a second terminal. You can check the service on port `8005` even when the other services are stopped.

```bash
BASE=http://127.0.0.1:8005
curl -sS "$BASE/health/"
```

You should see this response.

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

## Publish completed runs to Kafka

Kafka is off by default. Enable it when another application needs to know that a run finished, for example to update a savings report. The existing run endpoint still returns the simulation result directly.

### Start the publisher

Install the updated dependencies and apply the outbox migration in the service environment.

```bash
python -m pip install -r requirements.txt
python manage.py migrate
```

For a local broker, use an existing Kafka installation or start a single temporary broker with Docker in its own terminal.

```bash
docker run --rm -p 127.0.0.1:9092:9092 apache/kafka:4.2.2
```

If your broker disables automatic topic creation, provision `energy.run.completed` before publishing. With the Kafka CLI on your PATH, this command creates the topic on a single local broker.

```bash
kafka-topics.sh --bootstrap-server 127.0.0.1:9092 --create --if-not-exists \
  --topic energy.run.completed --partitions 1 --replication-factor 1
```

In the API terminal, enable event creation and start or restart Django.

```bash
export KAFKA_ENABLED=true
python manage.py runserver
```

In another terminal, activate the same environment and point the worker at the same database. The publisher uses a plaintext Kafka connection. Set `KAFKA_BOOTSTRAP_SERVERS` to a comma-separated broker list if needed.

```bash
source .venv/bin/activate
export KAFKA_ENABLED=true
export KAFKA_BOOTSTRAP_SERVERS=127.0.0.1:9092
python manage.py publish_run_events
```

Use `python manage.py publish_run_events --once` to process one batch of up to 50 eligible events and exit. A delivery failure stops the batch and gives a nonzero exit code in this mode.

### Read a completed run

[Create a run](#create-a-run) after enabling events. Inspect the topic with the Kafka CLI.

```bash
kafka-console-consumer.sh --bootstrap-server 127.0.0.1:9092 \
  --topic energy.run.completed --from-beginning --property print.key=true
```

The message key is the site UUID. The JSON value contains the cost summary and IDs. For example, the half-hour run above produces a message like this.

```json
{
  "event_id": "5757d630-3445-410e-b378-11b82299f166",
  "event_type": "energy.run.completed",
  "schema_version": 1,
  "occurred_at": "2026-06-01T12:31:00+00:00",
  "site_id": "8351a63f-a269-4549-adbe-59dc43a349fb",
  "run_id": 1,
  "baseline_cost_eur": 1.15,
  "optimized_cost_eur": 0.55,
  "savings_eur": 0.6
}
```

### Delivery and recovery

- With events enabled, Django saves the run and its outbox row in one transaction. If either write fails, both roll back. Runs created while events are disabled stay out of the queue.
- A stopped worker or unavailable broker leaves committed events in the database. The worker marks delivery only after Kafka acknowledges it. Failed sends become eligible again after 15 seconds. A crashed worker’s claim expires after 30 seconds.
- Delivery is at least once. A crash between acknowledgement and the database update can cause a repeat. Consumers should deduplicate by `event_id`. Retries may deliver an older run after a newer one.
- Published rows remain in the database. To check the pending count, run the following command from the service directory.

```bash
python manage.py shell -c 'from api.models import RunCompletedEvent; print(RunCompletedEvent.objects.filter(published_at__isnull=True).count())'
```
