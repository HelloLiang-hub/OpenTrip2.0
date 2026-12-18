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
<p align="center"><a href="#mobile-preview">Mobile preview</a> · <a href="#features">Features</a> · <a href="#quick-start">Quick start</a> · <a href="#how-planning-works">Architecture</a> · <a href="#project-structure">Project structure</a> · <a href="#faq">FAQ</a> · <a href="#contributing">Contributing</a></p>

**OpenTrip 2.0 is an open-source AI travel planner that checks routes, budgets travel time and revises your itinerary.** Give it your dates, stops, transport preferences and fixed bookings. It builds an editable mobile itinerary with places to eat, hotels and weather forecasts.

**Compare hotel commutes** · **Spot transit legs worth taking a taxi for** · **Replan around fixed bookings**

Self-host with Docker. Built with LangGraph, FastAPI, Vue 3 and AMap, OpenTrip works with OpenAI-compatible models that support native tool calling. [Meituan hotel recommendations](#meituan-hotel-recommendations) are available for local testing.

## Mobile preview

| Trip planner | Daily itinerary | Attraction map |
| :---: | :---: | :---: |
| ![Choose dates, destinations and transport](docs/screenshots/home.png) | ![Three days in Qingdao with daily stops and a map tab](docs/screenshots/book.png) | ![Route from the hotel to Zhanqiao Pier with metro and walking directions](docs/screenshots/map.png) |

Plan three days in Qingdao, review the daily itinerary and follow the transit route from the hotel to Zhanqiao Pier. Click any image to enlarge it.

## Features

### Two stops, 48 minutes apart. Why plan for nearly two hours of driving?

Day three of a Wanning road trip had just two stops. Adding the hotel in Shimei Bay changed the picture.

| Hotel → Dongshan Ridge | Ridge → Shenzhou Peninsula Lighthouse | Lighthouse → hotel | Total driving |
| :---: | :---: | :---: | :---: |
| 37 min | 48 min | 28 min | **1 h 53 min** |

The hotel legs alone accounted for **65 minutes**. OpenTrip includes your accommodation in daily routes so you can weigh the appeal of a beachfront stay against the drive. These estimates exclude parking and sightseeing.

### Meituan hotel recommendations

OpenTrip uses AMap to find hotels by default. The local Meituan integration adds hotel tiers, ratings, indicative prices and booking links.

1. **Shortlist hotels** by area, dates and preferred tier. Existing bookings and manual choices take precedence.
2. **Compare travel times** for up to three candidates in parallel using AMap. On a representative sightseeing day, OpenTrip checks the trip to the first stop and back from the last, then ranks options by route availability, tier match, travel time and rating.
3. **Try another hotel** to see how the route changes. Follow the Meituan link to book separately. Selecting a hotel never places an order.

> Meituan search is for administrators testing Club mode on localhost. It requires [additional configuration](docker-compose.meituan-local.yaml) and local credentials. Estimates cover the selected day. Check the branch, address and current price before booking.

### What happens when plans change?

| Situation | How OpenTrip handles it |
| --- | --- |
| A fixed 2 pm museum visit | Checks travel on both sides of the reservation, tries to revise the affected day and flags unresolved conflicts. |
| A long transit detour | Compares a taxi on that leg. It suggests a taxi for significant savings or as a fallback for unverified transit, with a fare estimate when available. |
| Lunch between stops | Uses travel guides and place lookups to suggest local food that fits the route and schedule. |
| Rain in the forecast | Weighs indoor and outdoor options where forecasts cover your dates. Sightseeing tips help you prioritize if time runs short. |
| A last-minute change | Browse daily maps, walking distances and transfers. Preview a swap or reorder, save it and undo the last change. |
| A multi-city trip | Set arrival points and times, check weather, track tasks and expenses, and export the itinerary as an image. |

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

**The model proposes an itinerary, map services supply travel data, and the backend decides whether to accept a revision.** The [LangGraph planner](backend/app/agents/trip_planner_agent.py) exposes tools for place lookups, route comparisons and travel research. FastAPI validates tool names, arguments and trip scope before execution and streams progress to Vue 3 over WebSocket.

### How does the agent decide what to look up?

Suppose you want lunch before a 2 pm museum reservation. The agent can choose among five tools and use each result to decide what to check next.

| Question | Tool | How the answer shapes the plan |
| --- | --- | --- |
| Which museum branch? | `resolve_location` | Match a specific AMap place before routing. |
| What do I need for entry? | `lookup_guides` | Check opening hours and reservation rules together. Missing evidence leaves the question open. |
| Where can I eat? | `search_nearby` | Look up nearby restaurants or parking if driving. |
| Can I arrive on time? | `compare_routes` | Check travel time and walking distance both to and from lunch. |
| Where could I stay nearby? | `find_hotels` | Find hotels around a resolved stop for further route checks. |

### From draft to itinerary

```mermaid
flowchart TD
    A["prepare · Gather constraints and research"] --> B["draft · Build daily plans"]
    B --> C["verify · Match hotels and check routes"]
    C --> D{"Untried day with issues and fewer than two repairs?"}
    D -->|Yes| E["repair · Revise one day and check it again"]
    E --> F{"Locks preserved and score improved?"}
    F -->|Yes| G["Accept revised day"]
    F -->|No| H["Keep original day"]
    G --> D
    H --> D
    D -->|No| I["finish · Flag unresolved issues and save"]
```

### Engineering highlights

**1. Revisions must earn their place.** A route might appear 20 minutes faster because one leg has no travel data. To avoid rewarding gaps, `score()` compares unresolved locations, unverified legs, schedule conflicts, walking constraints and distance, then total travel time, in that order. A revised day must preserve locked stops and times and score strictly better after verification.

**2. Taxi suggestions have a threshold.** When driving alternatives are allowed, the [routing service](backend/app/services/stay_routing.py) can check a driving fallback for unverified transit. Verified transit legs enter the comparison at 60 minutes. After allowing five minutes for pickup, a taxi must save at least 25 minutes and 30% of the transit time. An 80-minute transit ride versus a 45-minute drive saves 30 minutes after that allowance.

**3. Tools share a per-trip budget.** [RunBudget](backend/app/services/agent_budget.py) isolates each run with `ContextVar`. Default caps are 9 model calls, 12 Tavily searches and 85 AMap requests. Tool calls leave 12 AMap requests in reserve for verification. Identical lookups within a run share an async task. Failed lookups leave the cache so later calls can retry.

**4. Hotel search has a fallback.** The [Meituan integration](backend/app/services/meituan_hotel.py) keeps ratings, prices and booking links tied to the original listing while using AMap place IDs and coordinates for routing. Candidates are evaluated concurrently and deduplicated by place ID. Timeouts, unavailable search and empty matches fall back to the default hotel recommender.

**5. Stale previews cannot overwrite newer edits.** The [editing API](backend/app/api/routes/trip.py) issues a seven-minute preview token. On save, it checks the original itinerary fingerprint under a lock. If another tab has saved changes, the API returns `409` and requests a fresh preview. A successful save preserves the previous version for undo.

Club administrators can inspect tool calls, cache hits and repair outcomes in the trip usage view. A disconnected browser can reconnect to a running task. Restarting the server interrupts unfinished plans.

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

**Why does a public transit itinerary sometimes suggest a taxi?** A taxi can cover an unverified leg or save substantial time on a long transit ride. A [fare estimate](frontend/src/content/routeModeText.ts) appears only for a verified leg with a valid quote.

**Does OpenTrip book hotels?** No. Enter a hotel you have booked or choose one near your stops. For [Meituan recommendations](#meituan-hotel-recommendations), follow the link to confirm and book on Meituan.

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
