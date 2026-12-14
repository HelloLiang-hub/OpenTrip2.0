import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from app.models.schemas import Attraction, DayPlan, Location, RouteLeg
from app.services import stay_routing as routes


def run_case(transits, *, driving=True, transport="公交 / 地铁", missing=False, previous=None):
    async def run():
        stops = [
            Attraction(name=f"景点{i}", address="", location=Location(longitude=114.30+i*.02, latitude=30.6),
                       visit_duration=30, description="", location_verified=(i==0 or not missing))
            for i in range(2)
        ]
        day=DayPlan(date="2027-01-01",day_index=0,city="武汉",description="",transportation=transport,accommodation="无",
                    attractions=stops,route_legs=[previous] if previous else [])
        calls=[]
        def respond(req):
            path=req.url.path
            if path=="/v3/place/text":
                return httpx.Response(200,json={"status":"1","pois":[]})
            calls.append(path)
            if path.endswith("transit/integrated"):
                assert req.url.params["extensions"]=="all"
                data={"transits":transits}
            elif path.endswith("/driving"):
                assert req.url.params["extensions"]=="all"
                data={"paths":[{"duration":"240","distance":"2500","steps":[{"polyline":req.url.params["origin"]+";"+req.url.params["destination"]}]}]} if driving else {"paths":[]}
            else:
                data={"paths":[]}
            return httpx.Response(200,json={"status":"1","route":data})
        with patch.object(routes,"get_settings",lambda:SimpleNamespace(vite_amap_web_key="fixture")), patch.object(routes,"AMAP_INTERVAL",0):
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                await routes.enrich_routes(client,[day],transport)
        return day.route_legs[0], calls
    return asyncio.run(run())


def test_no_transit_uses_real_driving_polyline_and_keeps_original_preference():
    leg,calls=run_case([])
    assert calls==["/v3/direction/transit/integrated","/v3/direction/driving"]
    assert leg.mode=="driving" and leg.requested_mode=="transit" and leg.status=="verified"
    assert leg.duration_s==240 and leg.distance_m==2500 and len(leg.path)==2


def test_walk_only_candidate_does_not_replace_later_bus_option():
    walking={"duration":800,"segments":[{"walking":{"distance":1600}}]}
    metro={"duration":480,"segments":[{"bus":{"buslines":[{"name":"地铁 1 号线","polyline":"114.30,30.6;114.32,30.6"}]}}]}
    leg,calls=run_case([walking,metro])
    assert calls==["/v3/direction/transit/integrated"]
    assert leg.mode=="transit" and leg.status=="verified" and leg.requested_mode is None
    assert leg.steps[0].label=="地铁 1 号线"


def test_both_fail_or_endpoints_missing_no_invented_route():
    leg,calls=run_case([],driving=False)
    assert len(calls)==2
    assert leg.status=="unavailable" and leg.mode=="transit" and not leg.path
    leg,calls=run_case([],missing=True)
    assert not calls and leg.issue=="missing_endpoint"
    leg,calls=run_case([],transport="步行")
    assert calls==["/v3/direction/walking"] and leg.mode=="walking" and leg.status=="unavailable"


def test_existing_fallback_retained_when_endpoint_geometry_still_matches():
    previous=RouteLeg(origin="景点0",destination="景点1",mode="driving",requested_mode="transit",status="verified",
                      path=[[114.30,30.6],[114.32,30.6]],duration_s=200)
    leg,_=run_case([],driving=False,previous=previous)
    assert leg==previous
