"""桌面和移动真实浏览器验证。先启动 qa_cloud_server.py。"""
import os
from playwright.sync_api import sync_playwright, expect

URL="http://127.0.0.1:18765"
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("OPENTRIP_CHROMIUM") or None,args=["--no-sandbox"])
    for w,h in [(1320,900),(390,844)]:
        ctx=browser.new_context(viewport={"width":w,"height":h},is_mobile=w<500)
        page=ctx.new_page()
        errors=[]
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(URL+"/",wait_until="domcontentloaded")
        expect(page.get_by_role("heading",name="登录 OpenTrip",exact=True)).to_be_visible(timeout=9000)
        page.get_by_role("button",name="用邀请码加入").click()
        expect(page.locator("#arrival-invite-code")).to_be_visible()
        page.get_by_role("button",name="去登录").click()
        page.locator("#arrival-user").fill("openqa")
        page.locator("input[type=password]").fill("QA-local-only-24680")
        page.locator("button[type=submit]").click()
        page.wait_for_url("**/",timeout=10000)
        page.goto(URL+"/",wait_until="domcontentloaded")
        expect(page.get_by_role("heading",name="下一站，去哪儿？",exact=True)).to_be_visible(timeout=9000)
        page.get_by_role("button",name="增加停留天数").click()
        expect(page.locator("#stay-0")).to_have_value("3")
        page.get_by_role("button",name="添加城市").click()
        expect(page.locator("#city-1")).to_be_focused()
        page.get_by_role("button",name="移除第 2 个城市").click()
        expect(page.locator("#city-1")).to_have_count(0)
        page.locator("#city-0").fill("秦皇岛")
        page.get_by_role("option", name="秦皇岛市").click()
        page.locator("#departure-date").click()
        page.get_by_role("button", name="选择今天").click()
        expect(page.locator("#departure-date")).to_have_attribute("aria-expanded", "false")
        page.locator("#stay-0").fill("1")
        if not page.locator("#booked-hotel-0").is_visible():
            page.locator(".ot-booking-row summary").click()
        page.locator("#booked-hotel-0").fill("固定酒店")
        page.locator(".ot-form-cities > .ot-agent-constraints summary").click()
        page.get_by_text("不使用驾车备选").click()
        page.get_by_role("button",name="添加必去景点").click()
        page.get_by_label("必去景点").fill("必去礼堂")
        page.get_by_label("第几天").fill("1")
        page.locator("#fixed-time-0").click()
        time_dialog = page.get_by_role("dialog", name="预约时间")
        time_dialog.get_by_label("小时").select_option("09")
        time_dialog.get_by_label("分钟").select_option("00")
        time_dialog.get_by_role("button",name="确认时间").click()
        page.locator("button[type=submit]").click()
        page.wait_for_url("**/result?**",timeout=40000)
        page.get_by_role("button",name="旅行账单",exact=True).click()
        expect(page.locator(".expense-summary")).to_be_visible()
        page.get_by_role("button",name="行程概览",exact=True).click()
        page.locator("#day-toggle-0").click()
        expect(page.locator("#day-toggle-0")).to_have_attribute("aria-expanded","true")
        page.locator("#overview-map").click()
        page.get_by_role("button",name="放大地图",exact=True).click()
        page.get_by_role("button",name="还原地图",exact=True).click()
        page.locator(".ot-map-stop").first.click()
        page.get_by_role("button",name="下一站",exact=True).click()
        expect(page.locator(".ot-map-stop").nth(1)).to_have_attribute("aria-pressed","true")
        page.locator(".ot-map-return button").click()
        expect(page.locator("#day-toggle-0")).to_have_attribute("aria-expanded","true")
        actions = page.locator(".spot-adjust-actions[role=group]")
        expect(actions.first.get_by_role("button", name="换一个")).to_be_disabled()
        actions.nth(2).get_by_role("button", name="上移").click()
        expect(page.get_by_text("调整预览")).to_be_visible(timeout=10000)
        page.get_by_role("button",name="确认保存").click()
        expect(actions.nth(1)).to_have_attribute("aria-label", "海岸的调整操作")
        page.get_by_role("button",name="撤回上次修改").click()
        expect(actions.nth(1)).to_have_attribute("aria-label", "艺术馆的调整操作")
        page.goto(URL+"/admin",wait_until="domcontentloaded")
        usage_requests=[]
        page.on("request",lambda request:usage_requests.append(request.url) if request.url.endswith("/usage") else None)
        page.get_by_role("button",name="行程",exact=True).click()
        trigger=page.get_by_role("button",name="调用明细",exact=True).first
        expect(trigger).to_be_visible()
        assert not usage_requests
        with page.expect_response(lambda response: response.url.endswith("/usage")) as usage_response:
            trigger.click()
        details=usage_response.value.json()
        replay=page.get_by_role("region",name="Agent 流程回放")
        raw_calls=page.get_by_role("region",name="Agent 执行记录")
        expect(raw_calls).to_be_visible()
        if w<500:
            expect(replay).to_have_count(0)
            page.set_viewport_size({"width":320,"height":700})
            expect(raw_calls).to_be_visible()
            expect(replay).to_have_count(0)
        else:
            expect(replay.get_by_role("button",name="收集资料 已完成")).to_be_visible()
            expect(replay.get_by_role("button",name="整理结果 已完成")).to_be_visible()
            replay.get_by_role("button",name="核验路线").click()
            expect(replay.get_by_role("heading",name="核验路线")).to_be_visible()
            expect(replay.get_by_role("list",name="节点耗时")).to_be_visible()
            left=replay.get_by_role("navigation",name="规划流程")
            right=replay.get_by_role("region",name="所选节点明细")
            assert left.bounding_box()["x"]+left.bounding_box()["width"]<=right.bounding_box()["x"]+1
            assert len(usage_requests)==1,usage_requests
            if directory:=os.getenv("OPENTRIP_REPLAY_SCREENSHOTS"):
                replay.screenshot(path=os.path.join(directory,"流程回放-桌面新版.png"))
            more=replay.get_by_role("button",name="查看全部")
            expect(more).to_be_visible()
            more.click()
            expect(right.get_by_text("发现时间冲突",exact=True)).to_be_visible()
            replay.get_by_role("button",name="收起调用记录").click()
            page.set_viewport_size({"width":1024,"height":760})
            expect(replay).to_be_visible()
            assert replay.evaluate("el => el.scrollWidth <= el.clientWidth + 2")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")
            page.set_viewport_size({"width":900,"height":760})
            expect(replay).to_have_count(0)
            expect(raw_calls).to_be_visible()
            assert len(usage_requests)==1,usage_requests
            page.set_viewport_size({"width":w,"height":h})
            expect(replay).to_be_visible()
        expect(page.get_by_role("region",name="Agent 执行记录")).to_be_visible(timeout=10000)
        expect(raw_calls.get_by_text("发现时间冲突",exact=True)).to_be_visible()
        assert ctx.request.get(URL+"/api/auth/session").json()["user"]["role"]=="admin"
        assert not errors,errors
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")
        if w>=1024:
            boundary=lambda phase,outcome:{"phase":phase,"action":"workflow_node","outcome":outcome,
                "at":0,"elapsed_ms":0,"provider":"opentrip"}
            old={**details,"agent_events":[]}
            fallback={**details,"agent_events":[boundary("verify","started"),
                {"phase":"limit","action":"hotel_search","outcome":"queue_skipped","elapsed_ms":0,"at":0,"provider":"meituan"},
                {"phase":"verify","action":"meituan_hotel","outcome":"fallback_queue_timeout","elapsed_ms":4,"at":0,"provider":"meituan"},
                {"phase":"service","action":"amap","outcome":"ok","elapsed_ms":15,"at":0,"provider":"amap","tool_args":{"service":"nearby"}},
                boundary("verify","ok"),boundary("finish","started"),boundary("finish","ok")]}
            for fixture,label in [(old,"未记录"),(fallback,"未执行")]:
                page.get_by_role("button",name="关闭明细").click()
                handler=lambda route:route.fulfill(json=fixture)
                page.route("**/admin/trips/*/usage",handler)
                trigger.click()
                expect(replay.get_by_role("button",name=f"局部重排 {label}")).to_be_visible()
                if fixture is fallback:
                    panel=replay.get_by_role("region",name="所选节点明细")
                    expect(panel.get_by_text("预计排队超过上限，未调用美团")).to_be_visible()
                    expect(panel.get_by_text("美团排队未能完成，转高德兜底")).to_be_visible()
                    expect(panel.get_by_text("地图服务 · 周边搜索")).to_be_visible()
                page.unroute("**/admin/trips/*/usage",handler)
        print(f"{w}px PASS: 规划、锁定、预览保存、撤回、管理员轨迹")
        ctx.close()
    browser.close()
