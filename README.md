# HappyWater

**Every Drop. Fairly Managed.**

HappyWater is a water-resource management platform for small islands, coastal communities, and other places where reliable freshwater access is difficult. It gives residents a clear view of community conditions and a way to request additional water, while giving local officials one operations center for water levels, environmental risk, alerts, and explainable request-priority recommendations.

HappyWater is decision-support software. It helps officials allocate limited resources; it does not automatically decide who receives water or claim to predict disasters with certainty.

## The problem

Coastal and remote communities may depend on a fragile mix of reservoirs, groundwater, rainwater storage, desalination, and emergency reserves. Dry weather, saltwater intrusion, pollution, and high energy costs can make supply unreliable. During a shortage, residents need timely guidance and officials need a transparent, community-wide picture.

## The solution

HappyWater connects those two sides of the response:

- Citizens see the current water status, weather risk indicators, conservation guidance, and their own request history.
- Citizens can submit a validated water request and receive an immediate, explainable priority estimate.
- Officials see water sources, days of supply, environmental conditions, active alerts, and a priority-sorted request queue.
- Officials retain the final decision and can approve, partially approve, or deny each request with a written response.
- Alerts and request decisions persist in SQLite and appear across role-specific dashboards.

## Demo highlights

The seeded Harbor Point scenario is ready for a live demonstration:

- 1.84 million of 4 million gallons available: **46%**
- A community status of **Conservation**
- A clearly labeled simulated drought-risk indicator when OpenWeather is unavailable
- Requests from households and critical facilities with different transparent priority scores
- End-to-end citizen request and official review workflows

## Features

- Secure password hashing with Werkzeug
- Session authentication and server-side role authorization
- Separate citizen and official interfaces
- City-scoped access to administrative data
- Weighted community water-supply calculations
- Deterministic 0–100 priority recommendations with factor-by-factor explanations
- Full, partial, and denied request decisions
- Conservation, drought, emergency, weather, and general alerts
- OpenWeather current-condition integration with a reliable demo fallback
- Responsive, accessible, dependency-free data visualizations
- Friendly 403, 404, and 500 pages
- Realistic, idempotent seed data
- Automated workflow and service tests

## Architecture

```text
app/
├── auth/              Authentication routes
├── citizen/           Citizen dashboard and request workflow
├── official/          Operations dashboard, decisions, alerts, and water views
├── services/          Water, weather, and priority business logic
├── static/            CSS and progressive vanilla JavaScript
├── templates/         Reusable Jinja pages and components
├── decorators.py      Authentication and role guards
├── extensions.py      Shared Flask extensions
├── models.py          SQLAlchemy relational model
└── __init__.py        Flask application factory

tests/                 Pytest suite
config.py              Environment-driven configuration
seed.py                Idempotent Harbor Point demo data
run.py                 Local entry point
```

Routes are grouped into Flask blueprints. Business rules live in services instead of templates or route handlers, so water-status thresholds, weather interpretation, and priority scoring each have one clear source of truth.

## Technology

- Python 3.10+
- Flask
- Flask-SQLAlchemy
- SQLite
- Jinja templates
- HTML, CSS, and vanilla JavaScript
- Werkzeug password hashing
- OpenWeather current weather API
- Pytest

## Priority algorithm

The algorithm recommends an order for review; it never makes the final allocation decision. A score is calculated deterministically from understandable factors:

- request urgency
- type of need, such as medical or emergency need
- whether the requester represents critical infrastructure
- current community water status
- current environmental risk indicator
- requested volume relative to typical daily community use

Every request stores the factors that produced its score. Officials and citizens can expand **How was this calculated?** to see signed explanations such as `+40 High urgency`, `+20 Critical facility`, or `-10 Large requested volume`. Scores are clamped to 0–100 and grouped into Low, Medium, High, and Critical bands.

## Water status

HappyWater calculates a weighted percentage from gallons available across all sources:

| Availability | Status |
| --- | --- |
| 70–100% | Normal |
| 50–69.9% | Watch |
| 30–49.9% | Conservation |
| 0–29.9% | Critical |

Environmental risk can raise the effective operational status, but favorable weather never hides a low physical supply.

## Weather integration and demo mode

When `OPENWEATHER_API_KEY` is configured, HappyWater requests current conditions using the city's latitude and longitude. The service uses a short timeout, validates the response, caches successful results briefly, and translates observations into cautious indicators such as **Potential Drought Conditions**.

If the key is missing, the network is unavailable, the provider rejects the request, or a response is malformed, the service returns a stable Harbor Point scenario labeled **Demo weather data**. An API failure never prevents the dashboards or request workflow from loading.

## Installation

Create and activate a virtual environment.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the small dependency set:

```bash
pip install -r requirements.txt
```

## Environment setup

Copy `.env.example` to `.env` and replace the development secret. The OpenWeather key is optional.

```powershell
Copy-Item .env.example .env
```

```env
SECRET_KEY=replace-with-a-long-random-value
OPENWEATHER_API_KEY=
```

Never commit a real API key. If `OPENWEATHER_API_KEY` is empty, HappyWater deliberately uses its labeled demo-weather fallback.

## Database and seed data

Create or reset the demo records:

```bash
python seed.py
```

The seed script is safe to run again. It rebuilds the fictional Harbor Point scenario so the main demonstration always starts from a known state.

## Run locally

```bash
python run.py
```

Open `http://127.0.0.1:5000`.

### Demo credentials

| Role | Email | Password |
| --- | --- | --- |
| City official | `official@happywater.demo` | `demo123` |
| Citizen | `citizen@happywater.demo` | `demo123` |

These credentials are for demonstration only and are displayed on the login page.

## Run tests

```bash
pytest
```

The suite covers signup, login, role separation, request creation, explainable priority calculation, request decisions, alert creation, water-status thresholds, and weather fallback behavior.

## Suggested live demo

1. Open the landing page and enter the official demo.
2. Show Harbor Point at 46%, the Conservation banner, source levels, weather risk, and the prioritized queue.
3. Open a critical-facility request and expand its score explanation.
4. Sign out and enter the citizen demo.
5. Submit a memorable water amount and show the request receipt.
6. Return as the official, open that request, and partially approve it.
7. Return as the citizen and show the updated status and official response.
8. Create an official alert and refresh the citizen dashboard to demonstrate shared, persistent state.

## Future improvements

- Verified municipal identity and managed account recovery
- Audit logs and two-person approval for high-impact decisions
- Sensor ingestion and anomaly detection for suspected leaks
- Forecasting based on validated local climate and consumption data
- SMS, email, and push notifications
- GIS views and multi-community regional operations
- Localization and low-bandwidth/offline synchronization
- Formal accessibility and security audits

## Responsible use

HappyWater's scores are explainable recommendations based on the data entered into the demo. A production deployment would require community-specific policy review, data-quality controls, monitoring, appeal processes, privacy safeguards, and human oversight.
