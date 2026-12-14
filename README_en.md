<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/art/opentrip-wordmark-light.svg">
    <img src="frontend/public/art/opentrip-wordmark.svg" width="262" height="64" alt="OpenTrip">
  </picture>
</p>

<h1 align="center">OpenTrip 2.0</h1>
<p align="center"><strong>Agent Edition · Private development</strong><br>Plan around fixed bookings, check each route, and change one stop at a time.</p>
<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>
<p align="center"><a href="#highlights">Highlights</a> &nbsp;·&nbsp; <a href="#quick-start">Quick start</a> &nbsp;·&nbsp; <a href="#architecture">Architecture</a> &nbsp;·&nbsp; <a href="#development">Development</a></p>

## Highlights

Imagine a morning museum reservation followed by lunch across town. OpenTrip checks the travel time between stops. If the connection is too tight, the planner can revise the affected day while preserving fixed reservations.

| Feature | How it works |
| --- | --- |
| Trip overview | Specify must-see stops, dates, arrival times, and booked hotels. Replace or move a stop, preview the changes, then save or undo. |
| Route map | Compare journey time, walking, and transfers. When transit takes a long detour, the planner can suggest a taxi for that leg. Unverified routes stay labeled. |
| Hotels and dining | Compare neighborhoods against the daily route. With food preferences enabled, a restaurant can become a scheduled stop if the timing works. |
| Guides and weather | See what to prioritize during a short visit. When a forecast matches the city and date, the planner can favor indoor activities on wet days. |

## Quick start

Use Git with access to this private repository and Docker Compose.

```bash
git clone https://github.com/wangliangjava/OpenTrip2.0.git
cd OpenTrip2.0
cp -n .env.example .env
```

Edit the root `.env` before building.

| Service | Variables |
| --- | --- |
| OpenAI-compatible model with native tool calling | `LLM_BASE_URL`, `LLM_MODEL_ID`, `LLM_API_KEY` |
| Amap Web Service | `VITE_AMAP_WEB_KEY` |
| Amap browser map | `VITE_AMAP_WEB_JS_KEY`, `VITE_AMAP_SECURITY_JS_CODE` |
| Travel research and optional forecasts | `TAVILY_API_KEY`, optional `QWEATHER_*` settings |

```bash
docker compose up -d --build
```

Open [OpenTrip](http://127.0.0.1:7864) or the [API docs](http://127.0.0.1:7864/docs). Keep this unauthenticated instance on localhost. Browser map settings are bundled at build time. Restrict allowed domains and rebuild after changes.

## Architecture

Vue 3 and TypeScript render the itinerary and map. FastAPI serves the UI, exposes task status over HTTP and WebSocket, and handles validation and storage. The [LangGraph planner](backend/app/agents/trip_planner_agent.py) runs the following workflow.

```mermaid
flowchart LR
    A[Research] --> B[Draft] --> C[Verify routes]
    C -->|Conflict| D[Revise affected day]
    D -->|Up to two rounds| C
    C --> E[Save with unresolved issues marked]
```

The model requests tools. The backend executes them within per-trip limits. [Local edits](backend/app/services/itinerary_edits.py) protect fixed stops and reservations. Multi-user mode uses a separate SQLite volume and a private Fernet key.

## Development

- See the [setup and testing guide in Chinese](README_AGENT.md) for multi-user mode on port 7865 and isolated tests. Use separate keys, accounts, and data from 1.0.
- Keep credentials, cookies, databases, and local provider configuration outside Git. Meituan hotel search is a local experiment. Recommendations do not place bookings.
- **Next** — Explore Deep Agents for complex trips and parallelize hotel searches and route checks.
