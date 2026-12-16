"""Optional Chromium integration: run against a local viewer with prepared presets."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

OUTPUT = Path.cwd() / "output" / "AM-110"


def save(page, selector, path):
    with page.expect_download() as download:
        page.locator(selector).click()
    download.value.save_as(path)


def run(url, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    requests, errors = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1440, "height": 1060}, accept_downloads=True)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda item: errors.append(item.text) if item.type == "error" else None)
        page.on("request", lambda request: requests.append(request.url))
        page.goto(url)
        baseline, candidate = (page.locator(f'[data-slot="{index}"]') for index in (0, 1))
        for slot, height in [(baseline, "1.650 m"), (candidate, "1.780 m")]:
            expect(slot.locator(".height")).to_have_text(height, timeout=30_000)
            expect(slot.locator(".facts")).to_have_text("原檔含貼圖 · 58 骨")
        expect(page.locator('[aria-label="height"]')).to_have_value("1.78")
        expect(page.locator('#range-height')).to_have_text(re.compile(r"1.3 – 2"))
        base_record = page.request.get(f"{url}api/contract").json()["presets"][0]
        source_dir = OUTPUT / "runs" / base_record["id"]

        page.screenshot(path=evidence / "desktop.png", animations="disabled")
        for key in ("front", "back", "left", "right", "frontLeft", "frontRight", "backLeft", "backRight"):
            button = page.locator(f'[data-view="{key}"]')
            button.click()
            expect(button).to_have_attribute("aria-pressed", "true")
            save(page, "#save-image", evidence / f"presets-{key}.png")
        page.locator("#mode").select_option("wire")
        page.locator("#bones").check()
        save(page, "#save-image", evidence / "presets-wire-bones.png")
        page.locator("#mode").select_option("original")
        page.locator("#bones").uncheck()
        page.locator("#reset-camera").click()
        save(page, "#save-image", evidence / "presets-original.png")
        page.locator("#mode").select_option("neutral")

        canvas = baseline.locator("canvas")
        view = canvas.bounding_box()
        page.mouse.move(view["x"] + 100, view["y"] + 110)
        page.mouse.down()
        page.mouse.move(view["x"] + 180, view["y"] + 145, steps=4)
        page.mouse.up()
        expect(page.locator("#camera-readout")).to_contain_text("自由視角")
        before = page.locator("#camera-readout").inner_text()
        page.mouse.wheel(0, -120)
        expect(page.locator("#camera-readout")).not_to_have_text(before)
        page.locator("#reset-camera").click()
        expect(page.locator('[data-view="front"]')).to_have_attribute("aria-pressed", "true")

        candidate.locator("summary").first.click()
        candidate.locator('[name="glb"]').set_input_files({
            "name": "broken.glb", "mimeType": "model/gltf-binary", "buffer": b"invalid glb",
        })
        candidate.locator('[name="metadata"]').set_input_files(source_dir / "metadata.json")
        candidate.get_by_role("button", name="載入本機檔案").click()
        expect(candidate.locator(".slot-status")).to_contain_text("載入失敗")
        expect(candidate.locator(".height")).to_have_text("1.780 m")
        candidate.locator('[name="glb"]').set_input_files(source_dir / "character.glb")
        candidate.locator('[name="commit"]').fill(base_record["commit"])
        candidate.get_by_role("button", name="載入本機檔案").click()
        expect(candidate.locator(".height")).to_have_text("1.650 m")
        expect(candidate.locator(".identity")).to_contain_text("自填")
        candidate.get_by_role("button", name="載入自訂").click()
        expect(candidate.locator(".height")).to_have_text("1.780 m")

        page.locator('[aria-label="height"]').fill("2.01")
        page.locator("#rebuild").click()
        assert page.locator('[aria-label="height"]').evaluate("input => input.validity.rangeOverflow")
        expect(candidate.locator(".height")).to_have_text("1.780 m")
        page.locator("#reset-parameters").click()
        expect(page.locator('[aria-label="height"]')).to_have_value("1.65")
        expect(candidate.locator(".height")).to_have_text("1.780 m")
        page.locator('[aria-label="height"]').fill("1.72")
        page.locator('[aria-label="shoulder_width"]').fill("1.02")
        save(page, "#save-config", evidence / "candidate.json")
        expect(candidate.locator(".height")).to_have_text("1.780 m")
        initial_camera = page.locator("#camera-readout").inner_text()
        page.locator("#rebuild").click()
        expect(page.locator("#build-status")).to_contain_text("已載入重建候選", timeout=240_000)
        expect(candidate.locator(".height")).to_have_text("1.720 m")
        expect(page.locator("#camera-readout")).to_have_text(initial_camera)
        page.locator('#parameter-comparison summary').click()
        expect(page.get_by_role("row", name="shoulder_width 1 1.02")).to_have_class("changed")
        page.locator("#notes").fill("AM-110 browser check: 1.65 m vs 1.72 m; shoulder_width 1 vs 1.02.")
        save(page, "#save-review", evidence / "review.json")
        save(page, "#save-image", evidence / "rebuild-front.png")
        expected = {
            "stylized_female_western_01": "1.617",
            "anime_female_vita": "1.639",
            "anime_female_vivi": "1.353",
            "anime_female_victoria": "1.675",
            "anime_female_01": "2.000",
        }
        for model, height in expected.items():
            page.select_option("#model-id", model)
            controls = page.locator("#parameter-fields input")
            if model == "anime_female_01":
                expect(controls).to_have_count(16)
                page.locator('[aria-label="height"]').fill("2.00")
            else:
                expect(controls).to_have_count(0)
                expect(page.locator("#reset-parameters")).to_be_hidden()
            with page.expect_response(
                lambda r: r.url == url + "api/build", timeout=240000
            ) as response:
                page.click("#rebuild")
            reply = response.value
            assert reply.status == 201, reply.text()
            if model != "anime_female_01":
                assert reply.request.post_data_json == {
                    "model": model,
                    "parameters": {},
                }
            expect(page.locator("#build-status")).to_contain_text(
                "已載入重建候選", timeout=30000
            )
            expect(candidate.locator(".slot-label")).to_contain_text(model)
            measured = float(candidate.locator(".height").inner_text().split()[0])
            assert abs(measured - float(height)) < 0.0011, (model, measured)
            page.screenshot(path=evidence / (model + ".png"))
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=evidence / "mobile.png", animations="disabled")
        assert page.locator("body").evaluate("body => body.scrollWidth") <= 390
        browser.close()

    origin = urlsplit(url).netloc
    network = [request for request in requests if not request.startswith(f"blob:{url}")]
    assert network and all(urlsplit(request).netloc == origin for request in network), network
    assert not errors, errors
    review = json.loads((evidence / "review.json").read_text(encoding="utf-8"))
    config = json.loads((evidence / "candidate.json").read_text(encoding="utf-8"))
    left, right = review["models"]
    assert right["parameters"] == config["parameters"]
    assert right["source"]["sha256"] == left["source"]["sha256"]
    assert left["build"]["sha256"]["character.glb"] != right["build"]["sha256"]["character.glb"]
    assert (evidence / "rebuild-front.png").stat().st_size > 10_000
    print(f"PASS {len(network)} loopback HTTP requests, no browser errors; rebuilt {right['build']['id']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8765/")
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    run(args.url.rstrip("/") + "/", args.evidence)
