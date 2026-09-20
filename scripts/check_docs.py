"""Exercise the staged or hosted atlas. Requires Playwright + installed Chromium.
uv run --with playwright python scripts/check_docs.py URL [--local]
"""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument('url')
parser.add_argument('--local', action='store_true', help='Resolve docs.eisledger.com to localhost')
args = parser.parse_args()
base = args.url.rstrip('/')
with sync_playwright() as p:
    flags = ['--no-sandbox']
    if args.local:
        flags += ['--host-resolver-rules=MAP docs.eisledger.com 127.0.0.1']
    browser = p.chromium.launch(headless=True, args=flags)
    context = browser.new_context(viewport={'width': 1600, 'height': 1000}, accept_downloads=True)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    assert page.goto(base, wait_until='networkidle').status == 200
    def ready():
        page.wait_for_function("()=>['true','error'].includes(document.documentElement.dataset.ready)", timeout=120000)
        assert page.locator('html').get_attribute('data-ready') == 'true', page.locator('#empty-error').inner_text()
    ready()
    data = page.evaluate("fetch('./workflows.json').then(r=>r.json())")
    assert len(data) >= 29
    # Every reviewed graph must render every step, not just the landing graph.
    for flow in data:
        page.evaluate('(id)=>{location.hash="/"+id}', flow['id'])
        page.wait_for_function('(title)=>document.querySelector("#title").textContent===title', arg=flow['title'])
        ready()
        assert page.locator('#diagram .node').count() == len(flow['nodes']), flow['id']
        assert page.locator('#diagram .node[role=button]').count() == len(flow['nodes'])
    page.evaluate('location.hash="/overview"')
    page.wait_for_function('()=>document.querySelector("#title").textContent==="The whole journey"')
    ready()
    page.screenshot(path='/tmp/eisledger-docs-desktop.png')
    before = page.locator('#world').get_attribute('style')
    page.locator('#zoom-in').click()
    assert page.locator('#world').get_attribute('style') != before
    page.locator('#fit').click()
    box = page.locator('#canvas').bounding_box()
    before = page.locator('#world').get_attribute('style')
    page.mouse.move(box['x'] + 80, box['y'] + 170)
    page.mouse.down()
    page.mouse.move(box['x'] + 180, box['y'] + 220, steps=8)
    page.mouse.up()
    assert page.locator('#world').get_attribute('style') != before
    page.locator('#fit').click()
    page.locator('#diagram [data-node=route]').click()
    page.wait_for_function('()=>location.hash==="#/overview/route"')
    page.wait_for_function('()=>document.querySelector(".panel-title").textContent.includes("What kind of message")')
    page.locator('.panel-link').click()
    page.wait_for_function('()=>document.querySelector("#title").textContent==="Email routing"')
    ready()
    page.locator('#back').click()
    page.wait_for_function('()=>document.querySelector("#title").textContent==="The whole journey"')
    ready()
    page.locator('#search').fill('tax card')
    assert 0 < page.locator('#contents .nav-link').count() < 50
    assert page.locator('.search-hit').count() > 0
    page.locator('#search').fill('')
    # Source links and branch labels remain visible on a deep-linked accounting step.
    page.evaluate('location.hash="/invoice/coverage"')
    page.wait_for_function('()=>document.querySelector(".panel-title").textContent.includes("one line")')
    ready()
    assert page.locator('#coverage').text_content() == 'Experimental'
    page.locator('#review-note').fill('Review: mixed VAT rates? <script>unsafe()</script>')
    page.reload(wait_until='networkidle')
    ready()
    assert page.locator('#review-note').input_value().startswith('Review: mixed VAT rates?')
    assert page.locator('#details script').count() == 0
    with page.expect_download() as download:
        page.locator('#export-notes').click()
    content = Path(download.value.path()).read_text()
    assert 'invoice/coverage' in content and 'mixed VAT rates?' in content
    page.locator('#review-note').fill('')
    page.locator('#direction').click()
    ready()
    assert 'Horizontal' in page.locator('#direction').inner_text()
    page.locator('#fullscreen').click()
    page.wait_for_function('()=>document.fullscreenElement !== null')
    page.locator('#fullscreen').click()
    page.wait_for_function('()=>document.fullscreenElement === null')
    before = page.locator('#world').get_attribute('style')
    page.locator('#minimap').click(position={'x': 15, 'y': 15})
    assert page.locator('#world').get_attribute('style') != before
    # Keyboard users can reach and activate a node; canvas keys pan.
    page.locator('#canvas').focus()
    before = page.locator('#world').get_attribute('style')
    page.keyboard.press('ArrowRight')
    assert page.locator('#world').get_attribute('style') != before
    page.locator('#diagram [data-node=role]').focus()
    page.keyboard.press('Enter')
    page.wait_for_function('()=>location.hash==="#/invoice/role"')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.keyboard.press('Escape')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Mobile overflow'
    page.locator('#menu').click()
    page.locator('#contents a[href="#/refunds"]').click()
    page.wait_for_function('()=>document.querySelector("#title").textContent==="Refunds and chargebacks"')
    ready()
    assert not page.locator('#sidebar').is_visible()
    page.locator('#fit').click()
    page.screenshot(path='/tmp/eisledger-docs-mobile.png')
    # The standalone guide, snapshot and retained technical reference remain available.
    for path, marker in [('ACCOUNTANT_WALKTHROUGH.md', 'Cases to challenge'), ('STATE_MACHINE.md', 'Snapshot manifest'), ('snapshot.json', 'contentHash')]:
        response = page.evaluate('async ([path])=>{const r=await fetch(path);return {status:r.status,text:await r.text()}}', ['./'+path])
        assert response['status'] == 200 and marker in response['text']
    for path in ['/.env', '/experiments/jev/runs/', '/package.json', '/workflows.mjs']:
        assert page.evaluate('async path=>(await fetch(path)).status', path) == 404
    page.set_viewport_size({'width': 1440, 'height': 1000})
    page.goto(base+'/reference.html', wait_until='networkidle')
    page.wait_for_function('()=>document.documentElement.dataset.ready === "true"', timeout=120000)
    assert page.locator('.diagram svg').count() >= 15
    assert not errors, errors
    print(json.dumps({'workflows': len(data), 'steps': sum(len(w['nodes']) for w in data), 'graph_rendering': 'passed', 'pan_zoom_navigation_notes_export_keyboard_fullscreen_mobile': 'passed', 'technical_reference': 'passed', 'browser_errors': errors}))
    browser.close()
