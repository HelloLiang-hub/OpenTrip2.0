"""在隔离 QA 服务器上验证抵达表单与时间弹窗，使用模拟供应商。"""
import os

from playwright.sync_api import sync_playwright, expect

BASE="http://127.0.0.1:18765"
with sync_playwright() as p:
  for w,h in [(320,600),(390,844),(1280,900)]:
    b=p.chromium.launch(executable_path=os.getenv("OPENTRIP_CHROMIUM") or None,
                       args=["--no-sandbox","--no-zygote","--single-process"])
    c=b.new_context(viewport={"width":w,"height":h},is_mobile=w<500,has_touch=w<500)
    pg=c.new_page()
    errs=[]
    pg.on("pageerror",lambda error: errs.append(str(error)))
    pg.goto(BASE+"/")
    pg.locator("#arrival-user").fill("openqa")
    pg.locator("input[type=password]").fill("QA-local-only-24680")
    pg.locator("button[type=submit]").click()
    pg.locator("#city-0").fill("秦皇岛")
    pg.get_by_role("option",name="秦皇岛市").click()
    pg.locator("#departure-date").click()
    pg.get_by_role("button",name="选择今天").click()
    pg.locator("#stay-0").fill("1")
    pg.route("**/api/map/places/suggest?**",lambda route: route.fulfill(json={"items":[{
      "id":"P3","name":"固定酒店","address":"海滨路","category":"住宿服务;宾馆酒店;宾馆酒店",
      "typecode":"100100","stay_candidate":True,"location":{"longitude":119.10,"latitude":39.00}}]}))
    pg.locator(".ot-booking-row summary").click()
    pg.locator("#booked-hotel-0").fill("先前填写的酒店")
    pg.locator("#arrival-0 summary").click()
    pg.locator("#arrival-place-0").fill("固定酒店")
    item=pg.get_by_role("button",name="固定酒店 海滨路 住宿")
    expect(item).to_be_visible()
    if w<500: item.tap()
    else: item.click()
    stay=pg.get_by_role("checkbox",name="将此地点设为本次住宿")
    expect(stay).to_be_checked()
    expect(pg.get_by_role("button",name="指定住宿 固定酒店")).to_be_disabled()
    expect(pg.locator("#booked-hotel-0")).to_have_count(0)
    stay.uncheck()
    pg.locator(".ot-booking-row summary").click()
    expect(pg.locator("#booked-hotel-0")).to_be_editable()
    expect(pg.locator("#booked-hotel-0")).to_have_value("先前填写的酒店")
    stay.check()
    expect(pg.get_by_role("button",name="指定住宿 固定酒店")).to_be_disabled()
    time=pg.locator("#arrival-time-0")
    time.click()
    dialog=pg.get_by_role("dialog",name="或填写准确时间")
    expect(dialog).to_be_visible()
    box=dialog.bounding_box()
    assert box["x"]>=0 and box["x"]+box["width"]<=w+1 and box["y"]>=0 and box["y"]+box["height"]<=h+1,box
    dialog.get_by_label("小时").select_option("15")
    dialog.get_by_label("分钟").select_option("23")
    dialog.get_by_role("button",name="确认时间").click()
    expect(time).to_have_text("15:23")
    time.click()
    dialog.get_by_label("分钟").select_option("24")
    dialog.get_by_role("button",name="取消选择时间").click()
    expect(time).to_have_text("15:23")
    pg.get_by_text("必去景点与交通限制",exact=False).first.click()
    pg.get_by_role("button",name="添加必去景点").click()
    pg.get_by_label("必去景点",exact=True).fill("艺术馆")
    pg.get_by_label("第几天").fill("1")
    pg.locator("#fixed-time-0").click()
    fixed=pg.get_by_role("dialog",name="预约时间")
    expect(fixed).to_be_visible()
    fixed.get_by_label("小时").select_option("18")
    fixed.get_by_label("分钟").select_option("07")
    fixed.get_by_role("button",name="确认时间").click()
    expect(pg.locator("#fixed-time-0")).to_have_text("18:07")
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")
    pg.get_by_label("抵达后去哪").select_option("direct")
    with pg.expect_request(lambda req: req.method=="POST" and req.url.endswith("/api/trip/plan")) as got:
      pg.locator("button[type=submit]").click()
    body=got.value.post_data_json
    assert body["cities"][0]["arrival"]=={"poi_id":"P3","time":"15:23","onward":"direct","use_as_stay":True},body
    assert not body["cities"][0].get("booked_hotel") and "booked_hotel_poi_id" not in body["cities"][0],body
    assert body["required_stops"][0]["time"]=="18:07",body
    pg.wait_for_url("**/result?**",timeout=50000)
    pg.locator("#day-toggle-0").click()
    expect(pg.get_by_text("抵达 · 15:23",exact=False).first).to_be_visible()
    assert not errs,errs
    print(w,"PASS")
    c.close()
    b.close()
