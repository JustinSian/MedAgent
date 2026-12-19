"""Optional real browser test. The server and database are temporary."""

import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
out = next((Path(arg) for arg in sys.argv[1:] if not arg.startswith("--")), None)


def shot(p, name):
    if out:
        out.mkdir(exist_ok=True, parents=True)
        p.locator("#toast").wait_for(state="hidden")
        p.screenshot(path=str(out / (name + ".png")), animations="disabled")


def check_site(p, requests):
    click, find = p.click, p.locator
    expect(find(".pt-hero h1")).to_contain_text("处方复核")
    assert not p.context.cookies()
    assert find(".pt-photo").evaluate("(e)=>e.complete && e.naturalWidth > 0")
    shot(p, "site")
    for width, height in [
        (1920, 1024),
        (1280, 720),
        (1024, 768),
        (800, 940),
        (340, 670),
        (390, 844),
    ]:
        p.set_viewport_size({"width": width, "height": height})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
        shot(p, "site-" + str(width))
    click(".pt-hamburger")
    click('.pt-menu [href="#flow"]')
    click("#example button")
    expect(find("#example")).to_contain_text("过敏史缺失")
    click('.pt-steps [data-v="2"]')
    expect(find("#example")).to_contain_text("退回门店")
    click("#example button")
    expect(find("#example")).to_contain_text("重新进入")
    click(".pt-try")
    expect(find("#login")).to_be_visible()
    p.go_back()
    expect(find("#example")).to_be_visible()
    p.set_viewport_size({"width": 1440, "height": 900})
    click('.pt-menu [href="#flow"]')
    shot(p, "flow")
    click('.pt-menu [href="#faq"]')
    click(".pt-faqs summary")
    expect(find(".pt-faqs details[open]")).to_contain_text("跟随向导")
    click(".pt-help")
    shot(p, "help")
    find("#help-find").fill("模型不可用")
    expect(find("#help-results details")).to_have_count(1)
    find("#help-find").fill("abc-xxy")
    expect(find("#help-results")).to_contain_text("没有匹配")
    click(".pt-head .pt-brand")
    click('.pt-features button[data-v="1"]')
    expect(find("#modal")).to_contain_text("说明书")
    click('[data-a="close"]')
    click(".pt-actions .pt-btn")
    expect(find("#login")).to_be_visible()
    for width in (340, 390, 800, 1440):
        p.set_viewport_size({"width": width, "height": 900})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
        if width == 390:
            shot(p, "login-mobile")
    shot(p, "login")
    assert requests == [("GET", "session")], requests
    click("#login button.pt-btn")
    expect(find(".hub-welcome")).to_contain_text("药师工作台")
    expect(find(".hub-counts strong").first).to_have_text("6")
    assert ("GET", "overview") in requests
    assert all(not path.startswith(("board", "cases")) for _, path in requests)
    shot(p, "home")
    for width in (1280, 1024, 800, 340, 390):
        p.set_viewport_size({"width": width, "height": 844})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
        if width == 390:
            shot(p, "home-mobile")
    click(".inbox-icon")
    expect(find(".hub-short .hub-row")).to_have_count(6)
    click('[data-a="close"]')
    click('.hub-counts [data-v="returned"]')
    expect(find(".ticket")).to_have_count(0)
    expect(find(".filters [data-v=returned]")).to_have_class("on")
    p.go_back()
    expect(find(".hub-welcome")).to_be_visible()
    click('[data-a="tour"]')
    expect(find(".analysis.walk-focus")).to_be_visible()
    shot(p, "guide-mobile")
    p.set_viewport_size({"width": 1440, "height": 900})
    click(".hub-walk .primary")
    expect(find(".analysis .ref")).to_have_count(4)
    shot(p, "guide")
    click('.analysis [data-a="read"]')
    expect(find(".rd-current")).to_be_visible()
    click('[data-a="close"]')
    click(".hub-walk .primary")
    expect(find(".assistant.walk-focus")).to_be_visible()
    click(".hub-walk .primary")
    expect(find(".bottom.walk-focus")).to_be_visible()
    click(".hub-walk .primary")
    expect(find(".hub-walk")).to_have_count(0)
    assert not any(method == "POST" and path.startswith("cases") for method, path in requests)
    print("PASS site, mobile menu, help, explicit login, minimal overview, inbox and tour")


def check_roles(p, url):
    click, find = p.click, p.locator
    click(".profile")
    click('[data-a="switch-home"]')
    expect(find(".hub-welcome")).to_contain_text("店员工作台")
    expect(find(".hub-none")).to_be_visible()
    shot(p, "clerk")
    click('[data-a="tour"]')
    click('[data-a="sample"]')
    expect(find("#intake")).to_be_visible()
    click("#intake button.primary")
    expect(find(".paperTop")).to_contain_text("待复核")
    click(".brand")
    expect(find(".pt-hero")).to_be_visible()
    click(".pt-tools .pt-btn")
    expect(find(".hub-welcome")).to_contain_text("店员工作台")
    click(".profile")
    click('[data-a="logout"]')
    expect(find(".pt-hero")).to_be_visible()
    assert not p.context.cookies()
    p.goto(url + "/#label/406")
    expect(find("#login")).to_be_visible()
    click("#login button.pt-btn")
    expect(find("#rd-name")).to_have_text("布洛芬颗粒")
    click('[data-a="close"]')
    click(".profile")
    click('[data-a="logout"]')
    expect(find(".pt-hero")).to_be_visible()
    print(
        "PASS clerk onboarding, intake, switching roles, public return, logout and protected links"
    )


def check_reader(p, url):
    find, click = p.locator, p.click
    p.goto(url + "/#label/406")
    expect(find("#rd-name")).to_have_text("布洛芬颗粒")
    expect(find(".rd-index button")).to_have_count(17)
    expect(find(".rd-warnings button")).to_have_count(3)
    for width, height in [
        (1440, 900),
        (1280, 720),
        (1024, 768),
        (800, 940),
        (390, 844),
        (340, 670),
    ]:
        p.set_viewport_size({"width": width, "height": height})
        assert find("#modal").evaluate(
            "(d)=>d.scrollWidth<=d.clientWidth && d.scrollHeight<=d.clientHeight"
        )
        assert find(".rd-article").evaluate("(d)=>d.scrollWidth<=d.clientWidth")
        shot(p, "reader-" + str(width))
    p.set_viewport_size({"width": 390, "height": 844})
    find(".rd-switch select").select_option("5570")
    expect(find(".rd-current")).to_have_attribute("data-id", "5570")
    click('[data-r="toggle"]')
    click('[data-q="对照禁忌与注意事项"]')
    expect(find(".rd-cite")).to_have_count(2)
    expect(find(".rd-cite mark")).to_have_count(2)
    shot(p, "reader-chat-mobile")
    click('.rd-cite[data-id="5571"]')
    expect(find(".rd-current")).to_have_attribute("data-id", "5571")
    expect(find(".rd-article")).to_be_visible()
    p.set_viewport_size({"width": 1440, "height": 900})
    click('[data-r="reset"]')
    click('[data-q="哪些章节提到过敏？"]')
    expect(find(".rd-cite")).to_have_count(3)
    click('.rd-cite[data-id="5570"]')
    expect(find(".rd-current .rd-hit")).to_have_text("过敏")
    expect(find(".rd-current")).to_have_attribute("data-id", "5570")
    shot(p, "reader-evidence")
    click('[data-q="只看禁忌"]')
    expect(find(".rd-turn").last.locator(".rd-cite")).to_have_count(1)
    click(".rd-turn:last-child .rd-trace summary")
    expect(find(".rd-turn").last.locator(".step")).to_have_count(3)
    find("#rd-ask textarea").fill("检查资料缺口")
    find("#rd-ask textarea").press("Enter")
    expect(find(".rd-gap")).to_have_count(3)
    click('.rd-gap[data-id="14125"]')
    expect(find(".rd-current")).to_have_attribute("data-id", "14125")
    find("#rd-find").fill("肾功能")
    expect(find("#rd-count")).to_have_text("1/3")
    find("#rd-find").press("Enter")
    expect(find("#rd-count")).to_have_text("2/3")
    click('[data-r="prev"]')
    expect(find("#rd-count")).to_have_text("1/3")
    find("#rd-find").fill("<b>.*(")
    expect(find("#rd-count")).to_have_text("无匹配")
    click('[data-r="clear"]')
    expect(find(".rd-article mark")).to_have_count(0)
    p.keyboard.press("Escape")
    expect(find("#modal")).not_to_be_visible()
    print(
        "PASS reader: grouped navigation, small screens, scoped query, quote, trace, gaps, find, keyboard"
    )


def check_agent(p, url, live):
    p.set_viewport_size({"width": 1440, "height": 900})
    p.goto(url + "/#login")
    click, find = p.click, p.locator
    p.set_default_timeout(45000 if live else 7000)
    click("#login button.pt-btn")
    click('.hub-row[data-v="1026"]')
    expect(find(".ticket")).to_have_count(6)
    click(".model-trigger")
    expect(find(".model-options")).to_contain_text("本地规则")
    shot(p, "models")
    click('[data-a="use-model"][data-v="rules"]')
    expect(find(".model-trigger")).to_have_text("本地规则")
    if live:
        click(".model-trigger")
        click('[data-a="use-model"][data-v="local"]')
        expect(find(".model-trigger")).to_contain_text("qwen2.5:1.5b")
    click(".smart-plan")
    expect(find(".reply .plan-path span")).to_have_count(4)
    expect(find(".reply")).to_contain_text("未发送")
    shot(p, "planner-response")
    click(".reply > details:not(.ref) > summary")
    if live:
        expect(find(".plan-proposal")).to_contain_text("模型提议")
    shot(p, "planner")
    find("#ask textarea").fill("第一种药的瘀斑和出血相关说明在哪一段")
    click("#ask button")
    expect(find(".reply").last).to_contain_text("#21826")
    click(".reply:last-child [data-a=read]")
    click('[data-r="hybrid"]')
    find("#rd-ask textarea").fill("哪些文字说到瘀斑和紫癜")
    click("#rd-ask button")
    expect(find(".rd-cite").first).to_have_attribute("data-id", "21826")
    expect(find(".retrieval-note")).to_contain_text("向量检索" if live else "BM25")
    click(".rd-trace summary")
    expect(find("#rd-chat .rank-grid")).to_be_visible()
    shot(p, "retrieval")
    click(".rd-cite:first-of-type")
    expect(find(".rd-current")).to_have_attribute("data-id", "21826")
    click('[data-a="close"]')
    click('[data-v="metrics"]')
    click('[data-a="dashboard"][data-v="runs"]')
    expect(find(".mon-activity tbody tr")).to_have_count(3)
    shot(p, "monitor")
    click('[data-a="runtrace"]')
    expect(find(".mon-detail").first).to_be_visible()
    shot(p, "agent-trace")
    click('[data-a="close"]')
    find("#mon-kind").select_option("case")
    expect(find(".mon-activity tbody tr")).to_have_count(2)
    for width in (1024, 820, 390, 340):
        p.set_viewport_size({"width": width, "height": 844})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if width == 390:
            shot(p, "monitor-mobile")
    click('[data-a="alltools"]')
    expect(find("#modal table")).to_be_visible()
    click('[data-a="close"]')
    print(
        "PASS planner, retrieval, citations, tool traces, filtered metrics and mobile. Local LLM:",
        live,
    )


def check_showcase(p):
    click, find = p.click, p.locator
    click(".pt-actions .pt-btn")
    expect(find("#login")).to_contain_text("仅可选择预设")
    click("#login .pt-btn")
    click(".hub-row[data-v='1024']")
    expect(find("#ask textarea")).to_have_count(0)
    click(".smart-plan")
    expect(find(".reply")).to_contain_text("未发送")
    find("#ask select").select_option("第一种药的禁忌")
    click("#ask button")
    expect(find(".reply")).to_have_count(2)
    shot(p, "showcase")
    click('[data-v="return"]')
    find("#decision select").select_option(index=1)
    click("#decision .primary")
    click('.bottom [data-a="switch"]')
    click('[data-a="revise"]')
    expect(find("#intake textarea")).not_to_be_editable()
    expect(find("#intake [name=allergy]")).to_have_value("自述无")
    click("#intake .primary")
    expect(find(".paperTop")).to_contain_text("待复核")
    click('nav [data-v="home"]')
    click('[data-a="new"]')
    click('[data-a="sample"][data-v="0"]')
    click("#intake .primary")
    expect(find(".paperTop")).to_contain_text("RX-1027")
    click('nav [data-v="library"]')
    find("#lookup").select_option("布洛芬颗粒")
    expect(find(".drugs button").first).to_contain_text("布洛芬颗粒")
    click(".drugs button")
    click('[data-q="哪些章节提到过敏？"]')
    expect(find(".rd-cite")).to_have_count(3)
    click('[data-q="只看禁忌"]')
    expect(find(".rd-turn").last.locator(".rd-cite")).to_have_count(1)
    click('[data-r="hybrid"]')
    find("#rd-ask select").select_option("需要放在什么温度和湿度条件下")
    click("#rd-ask button")
    expect(find(".rd-turn").last.locator(".rd-cite").first).to_have_attribute("data-id", "5575")
    p.set_viewport_size({"width": 390, "height": 844})
    assert find("#modal").evaluate("(d)=>d.scrollWidth<=d.clientWidth")
    print(
        "PASS showcase: fixed case, prompts, decisions, revision, catalog, label follow-up and retrieval"
    )


def check_private(p):
    click, find = p.click, p.locator
    click(".pt-actions .pt-btn")
    find("#login [type=password]").fill("incorrect")
    with p.expect_response(
        lambda r: r.url.endswith("/api/session") and r.request.method == "POST"
    ) as rejected:
        click("#login .pt-btn")
    assert rejected.value.status == 401
    expect(find("#login-error")).to_contain_text("不正确")
    find("#login [type=password]").fill(os.environ["MED_PHARMACIST_PASSWORD"])
    click("#login .pt-btn")
    expect(find(".hub-none")).to_be_visible()
    click(".profile")
    expect(find('[data-a="switch-home"]')).to_have_count(0)
    click('[data-a="logout"]')
    expect(find(".pt-hero")).to_be_visible()
    print("PASS private: sign-in rejection, password, empty overview, no role switch, logout")


def check_provider_picker(p):
    click, find = p.click, p.locator
    click(".pt-actions .pt-btn")
    click("#login .pt-btn")
    click('.hub-row[data-v="1026"]')
    find("#ask textarea").fill("第一种药的禁忌")
    click(".model-trigger")
    expect(find(".model-options button")).to_have_count(5)
    shot(p, "model-options")
    click('[data-a="use-model"][data-v="openai"]')
    expect(find("#modal")).to_contain_text("API 费用")
    click("#modal button.ghost")
    expect(find(".model-trigger")).to_have_text("本地规则")
    for name in ["openai", "deepseek", "compatible"]:
        click(".model-trigger")
        click(f'[data-a="use-model"][data-v="{name}"]')
        click('[data-a="accept-model"]')
        expect(find("#ask textarea")).to_have_value("第一种药的禁忌")
        expect(find("#ask small")).to_contain_text("所选服务")
    # This direct lookup must never need any provider.
    click("#ask button")
    expect(find(".reply")).to_contain_text("本地路由")
    click(".model-trigger")
    click('[data-a="use-model"][data-v="rules"]')
    expect(find(".reply")).to_have_count(1)
    expect(find(".model-trigger")).to_have_text("本地规则")
    print("PASS model picker: scope notice, cancel, confirmation, draft and history retained")


def flow(url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chromium", headless=True)
        p = browser.new_page(viewport={"width": 1440, "height": 900}, locale="zh-CN")
        errors = []

        def capture_error(m):
            if m.type != "error":
                return
            if (
                "--private" in sys.argv
                and m.location["url"].endswith("/api/session")
                and "401" in m.text
            ):
                return
            errors.append(m.text)

        p.on("console", capture_error)
        p.on("pageerror", lambda err: errors.append(str(err)))
        p.set_default_timeout(6000)
        requests = []
        p.on(
            "request",
            lambda r: (
                requests.append((r.method, r.url.split("/api/")[1])) if "/api/" in r.url else None
            ),
        )
        p.goto(url)
        find = p.locator
        click = p.click
        try:
            if "--providers" in sys.argv:
                check_provider_picker(p)
                assert not errors, errors
                return
            if "--showcase" in sys.argv or "--private" in sys.argv:
                if "--showcase" in sys.argv:
                    check_showcase(p)
                else:
                    check_private(p)
                assert not errors, errors
                return
            check_site(p, requests)
            expect(find(".ticket")).to_have_count(6)
            expect(find(".issue.blocker")).to_be_visible()
            shot(p, "desktop")
            for width, height in [
                (1280, 720),
                (1024, 768),
                (800, 940),
                (390, 844),
                (340, 670),
            ]:
                p.set_viewport_size({"width": width, "height": height})
                if width == 390:
                    click('[data-a="mobile"][data-v="list"]')
                    shot(p, "mobile-queue")
                    click(".ticket.chosen")
                    expect(find(".paperTop")).to_be_visible()
                    shot(p, "mobile")
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
            p.set_viewport_size({"width": 1440, "height": 900})
            click('[data-v="refs"]')
            expect(find(".analysis .ref")).to_have_count(4)
            click('[data-v="trace"]')
            expect(find(".analysis .step")).to_have_count(6)
            find("#ask textarea").fill("第一种药的禁忌")
            click("#ask button")
            expect(find(".reply .ref")).to_contain_text("华法林钠片")
            shot(p, "trace")
            click('.reply [data-a="read"]')
            expect(find(".rd-current h3")).to_contain_text("禁忌")
            click('[data-a="close"]')
            click('[data-a="ask"][data-v="起草沟通反馈"]')
            expect(find(".reply").last).to_contain_text("未发送")
            click('[data-v="return"]')
            find("#decision textarea").fill("请核对原处方信息")
            click("#decision button.primary")
            expect(find(".paperTop .tag")).to_have_text("待补充")
            click('.bottom [data-a="switch"]')
            click('[data-a="revise"]')
            find("#intake [name=note]").fill("已补充门诊核实记录")
            click("#intake button.primary")
            expect(find(".paperTop .tag")).to_have_text("待复核")
            click('.bottom [data-a="switch"]')
            click('[data-v="refer"]')
            find("#decision textarea").fill("已登记转交上级药师")
            click("#decision button.primary")
            expect(find(".paperTop .tag")).to_have_text("已转交")
            with p.expect_download() as download:
                click('[data-a="export"]')
            assert "v4" in download.value.suggested_filename
            click('[data-a="new"]')
            click('[data-a="start"]')
            click('[data-a="sample"][data-v="3"]')
            click("#intake button.primary")
            click('.bottom [data-a="switch"]')
            click('[data-v="archive"]')
            find("#decision textarea").fill("已人工核对演示资料")
            click("#decision button.primary")
            expect(find(".paperTop .tag")).to_have_text("已归档")
            click('[data-v="metrics"]')
            expect(find(".statistics strong").first).to_have_text("7")
            shot(p, "board")
            click('[data-v="library"]')
            find("#lookup").fill("华法林")
            click('.drugs button:has-text("华法林钠片")')
            expect(find(".dbody")).to_contain_text("华法林")
            click('[data-a="close"]')
            click('[data-v="log"]')
            click('button[data-a="openlog"][data-v="1026"]')
            expect(find(".event")).to_have_count(4)
            p.reload()
            expect(find(".event")).to_have_count(4)
            click('[data-a="page"][data-v="desk"]')
            expect(find(".ticket")).to_have_count(5)
            check_reader(p, url)
            check_roles(p, url)
            check_agent(p, url, "--local" in sys.argv)
            assert not errors, errors
            print(
                "PASS browser: desktop/mobile, citations, trace, follow-up, return, amend, refer, export, new, archive, metrics, labels, timeline, reload"
            )
        except Exception:
            print("Browser errors", errors)
            print(find("body").inner_text()[-700:])
            shot(p, "failure")
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        for name in tuple(os.environ):
            if name.startswith("MED_"):
                del os.environ[name]
        os.environ.update(
            MED_DB=str(Path(tmp) / "desk.db"),
            MED_MODE="showcase"
            if "--showcase" in sys.argv
            else "private"
            if "--private" in sys.argv
            else "demo",
            MED_CLERK_PASSWORD=os.urandom(20).hex(),
            MED_PHARMACIST_PASSWORD=os.urandom(20).hex(),
            MED_SECURE_COOKIE="0",
            MED_ENABLE_MODEL="0",
            MED_OLLAMA_MODEL="qwen2.5:1.5b" if "--local" in sys.argv else "",
            MED_OLLAMA_EMBED="nomic-embed-text:latest" if "--local" in sys.argv else "",
        )
        if "--local" in sys.argv:
            expect.set_options(timeout=40000)
        if "--providers" in sys.argv:
            import httpx

            def offline(*args, **kwargs):
                raise AssertionError("The picker test may not call external providers.")

            httpx.post = offline
            os.environ.update(
                MED_ENABLE_MODEL="1",
                MED_OPENAI_MODEL="gpt-4.1-mini",
                MED_DEEPSEEK_MODEL="deepseek-flash",
                MED_COMPATIBLE_MODEL="team/instruct",
                MED_OLLAMA_MODEL="qwen2.5:1.5b",
                MED_DEFAULT_MODEL="rules",
                MED_COMPATIBLE_BASE_URL="https://gateway.example/v1",
                MED_OPENAI_KEY="ui-test-only",
                MED_DEEPSEEK_KEY="ui-test-only",
                MED_COMPATIBLE_KEY="ui-test-only",
            )
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config("app.desk.server:app", log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(300):
                if server.started:
                    break
                time.sleep(0.1)
            assert server.started
            flow(f"http://127.0.0.1:{sock.getsockname()[1]}")
        finally:
            server.should_exit = True
            thread.join(8)
