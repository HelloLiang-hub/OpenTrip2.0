<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/art/opentrip-wordmark-light.svg">
    <img src="frontend/public/art/opentrip-wordmark.svg" width="262" height="64" alt="OpenTrip">
  </picture>
</p>

<h1 align="center">OpenTrip 2.0</h1>
<p align="center"><strong>Build a day-by-day itinerary around your bookings, hotel and must-see stops.</strong></p>
<p align="center">
  <a href="LICENSE"><img alt="GPL-2.0-only" src="https://img.shields.io/badge/license-GPL--2.0--only-22577A"></a>
  <img alt="Vue 3" src="https://img.shields.io/badge/Vue-3-34866B">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-00796B">
  <img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-334155">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-1673B1">
</p>
<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong> · <a href="https://120.26.5.224:7865/intro">Product tour (中文)</a></p>
<p align="center"><a href="#mobile-preview">Mobile preview</a> · <a href="#features">Features</a> · <a href="#quick-start">Quick start</a> · <a href="#how-planning-works">How planning works</a> · <a href="#project-structure">Project structure</a> · <a href="#faq">FAQ</a> · <a href="#contributing">Contributing</a></p>

**OpenTrip 2.0 is an open-source AI travel planner you can self-host with Docker.** It uses LangGraph to plan each day and AMap to look up places and check routes. You can review and edit the itinerary on your phone.

Start with your hotel, must-see stops and timed bookings. Want to swap a stop? Preview how the change affects travel time on both sides before saving.

## Mobile preview

| Trip planner | Daily itinerary | Attraction map |
| :---: | :---: | :---: |
| ![Choose dates, destinations and transport](docs/screenshots/home.png) | ![Three days in Qingdao with daily stops and a map tab](docs/screenshots/book.png) | ![Route from the hotel to Zhanqiao Pier with metro and walking directions](docs/screenshots/map.png) |

Plan three days in Qingdao, review the daily itinerary and follow the transit route from the hotel to Zhanqiao Pier. Click any image to enlarge it.

## Features

**Can you fit lunch in the old town before a 2 pm museum booking?** OpenTrip checks both the trip to the restaurant and the onward journey to the museum. If time is tight, the agent tries to rearrange that day and flags any legs it still cannot verify.

| Task | What you can do |
| --- | --- |
| Plan a multi-city trip | Set must-see stops, timed reservations, arrival points and booked hotels. Preview route changes before saving a swap or reordering stops. Undo edits if needed. |
| Explore the map | Filter by day and tap numbered markers to move between stops. Compare travel time, walking distance and transfers. Unverified legs are clearly marked. |
| Compare transit and taxis | When you select public transit, OpenTrip suggests a taxi for legs where it saves time or transit is unavailable. Fare estimates appear when available. |
| Find hotels and restaurants | See neighborhoods and hotels near your stops. Choose a food preference to include restaurants that fit your route and schedule. Hotel suggestions never trigger a booking. |
| Adapt to the weather | Review sightseeing tips and daily forecasts. When forecast data covers your dates, the planner considers rain and snow when scheduling outdoor activities. |
| Stay organized | Check off departure tasks, log individual expenses and see how much of your budget went to transport, lodging and meals. |

## Quick start

Install Git and Docker with the Compose plugin. The commands below work on macOS, Linux and WSL.

### 1. Get the source

```bash
git clone https://github.com/HelloLiang-hub/OpenTrip2.0.git
cd OpenTrip2.0
cp -n .env.example .env
```

### 2. Configure services

Edit `.env` in the project root before the first build. See the [configuration template](.env.example) for examples.

| Service | Variables | Purpose |
| --- | --- | --- |
| OpenAI-compatible model | `LLM_BASE_URL`, `LLM_MODEL_ID`, `LLM_API_KEY` | Choose a model with native tool calling. |
| AMap Web Service | `VITE_AMAP_WEB_KEY` | The backend looks up places, routes and weather. |
| AMap JavaScript API | `VITE_AMAP_WEB_JS_KEY`, `VITE_AMAP_SECURITY_JS_CODE` | Renders the browser map. Restrict allowed domains and rebuild after changes. |
| Tavily | `TAVILY_API_KEY` | Searches public travel guides. Required to submit plans in Club mode. |
| QWeather (optional) | `QWEATHER_*` | OpenTrip uses AMap weather by default. |
| Roadbook QR code (optional) | `VITE_OPENTRIP_PUBLIC_ORIGIN` | Set a public origin such as `https://travel.example.com`. The current site is the fallback. The QR code links to `/intro` and is omitted if neither site has a suitable HTTPS address. Rebuild after changes. |

### 3. Start the single-user edition

```bash
docker compose up -d --build
docker compose ps
```

Open [OpenTrip](http://127.0.0.1:7864) or the [API docs](http://127.0.0.1:7864/docs). For a first trip, try three days in Qingdao with Zhanqiao Pier as a required stop. Choose public transit, generate the itinerary and open the map to inspect each leg.

**Single-user mode has no authentication. Keep it off the public internet.** For separate accounts, invitations and an admin dashboard, follow the [Club setup guide](README_AGENT.md#亲友版) (in Chinese). Club mode uses a separate key and data volume and defaults to port `7865`.

Run `docker compose logs -f trip-planner` to follow logs or `docker compose down` to stop the service. A named Docker volume stores trip data.

## How planning works

Vue 3 and TypeScript power the itinerary and map. FastAPI executes tool calls and streams progress over WebSocket. LangGraph coordinates route checks and limits retries.

```mermaid
flowchart TD
    A[Collect bookings, preferences and place data] --> B[Draft daily itineraries]
    B --> C[Check travel times and connections]
    C -->|Conflict and fewer than two retries| D[Revise affected days only]
    D --> C
    C -->|Checks passed or retry limit reached| E[Flag unresolved issues and save]
```

A disconnected browser can reconnect to the same task. Restarting the server interrupts any plan still in progress.

## Project structure

To trace a planning request, start with the [client services](frontend/src/services/), follow the [trip API](backend/app/api/routes/trip.py), then see how the [planning agent](backend/app/agents/trip_planner_agent.py) calls tools.

```text
OpenTrip2.0/
├── frontend/
│   ├── src/
│   │   ├── main.ts               Vue entry point
│   │   ├── views/                Planner, itinerary, settings and admin pages
│   │   ├── components/           Map and itinerary export components
│   │   ├── content/              Itinerary layouts, imagery and transport labels
│   │   ├── services/             Client services and API calls
│   │   ├── styles/               Shared styles and mobile layouts
│   │   └── i18n/                 Translations
│   └── public/art/               Brand assets and travel photos
├── backend/
│   ├── app/
│   │   ├── api/                  FastAPI entry point and routes
│   │   ├── agents/               LangGraph planning workflow
│   │   ├── services/             Route checks, edits and integrations
│   │   ├── models/               Request and itinerary schemas
│   │   ├── memory/               Travel preference memory
│   │   └── club/                 Club accounts, access and usage
│   └── tests/                    Backend tests
├── scripts/                      Isolated test server and browser checks
├── docs/                         Screenshots, photo credits and map notes
├── .env.example                  Environment template
├── Dockerfile                    Frontend build and backend packaging
├── docker-compose.yaml           Single-user deployment
└── docker-compose.club.yaml      Club overrides
```

## FAQ

### Deployment and costs

**Can I plan trips offline if I self-host?** The default setup needs internet access. The app and trip data can stay on your device, but planning sends requests to the model, map and search services you configure. Each provider sets its own quotas and fees.

**Can I use my own model?** Yes. Use an OpenAI-compatible endpoint with native tool calling. Set `LLM_BASE_URL`, `LLM_MODEL_ID` and `LLM_API_KEY` in the [configuration template](.env.example) after copying it to `.env`.

**Can my family use OpenTrip on their phones?** A mobile browser can open any deployment it can reach. No app installation is required. Use [Club mode](README_AGENT.md#亲友版) for individual accounts and invitations. The default address, `127.0.0.1`, works only on the host device.

### Routes and hotels

**Is every route on the map verified?** Check the label on each leg. OpenTrip flags missing or uncertain location and route data. Use live navigation on the day of travel.

**Why does a public transit itinerary sometimes suggest a taxi?** A taxi may save time or cover a leg where transit is unavailable. A [fare estimate](frontend/src/content/routeModeText.ts) appears only for a verified leg with a valid quote.

**Does OpenTrip book hotels?** No. Enter a hotel you have booked or choose one near your stops. The default setup searches AMap for hotels. Meituan hotel search is limited to local testing.

## Contributing

| Entry point | What to explore |
| --- | --- |
| [Planning agent](backend/app/agents/trip_planner_agent.py) | Tool calls, graph nodes and route checks |
| [Itinerary edits](backend/app/services/itinerary_edits.py) | How edits preserve bookings and required stops |
| [Itinerary view](frontend/src/views/Result.vue) | Daily schedules, the map and travel tools |
| [Development and testing guide](README_AGENT.md) (Chinese) | Club setup, backend tests, frontend builds and browser checks |

Issues and pull requests are welcome. For route problems, include an anonymized example with the city, transport mode, steps to reproduce and expected result. Keep credentials, cookies, personal bookings and databases out of reports and commits.

## License

OpenTrip source code is licensed under the [GNU General Public License, version 2 only](LICENSE) (`GPL-2.0-only`). Photos retain their individual licenses. See [photo credits](docs/PHOTO-CREDITS.md) and [copyright notices](NOTICE.md).
