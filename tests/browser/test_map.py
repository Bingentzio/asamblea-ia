"""The debate map: who supports, qualifies or rebuts whom, with the demo connection."""

import re

from playwright.sync_api import expect

from .test_pages import convene_by_api, wait_until_stopped


def open_map(page, server):
    review_id = convene_by_api(page, server)
    wait_until_stopped(page, server, review_id)
    page.goto(f"{server.url}/#/revision/{review_id}")
    page.get_by_role("link", name="Mapa del debate").click()
    expect(page).to_have_url(re.compile(rf"#/revision/{review_id}/mapa$"))
    return review_id


def test_the_map_draws_the_speakers_around_the_proposal(app_page, server):
    page = app_page
    open_map(page, server)
    # Three speakers and the proposal in the middle.
    expect(page.locator(".map-node")).to_have_count(4)
    expect(page.get_by_role("button", name=re.compile(r"^La propuesta: ver"))).to_be_visible()
    # Arrows are drawn (a straight vertical one has no width, so do not ask for it to be "visible").
    expect(page.locator(".map-link")).not_to_have_count(0)
    expect(page.get_by_text("No mide quién tiene razón.", exact=False)).to_be_visible()


def test_an_arrow_opens_what_was_said(app_page, server):
    page = app_page
    open_map(page, server)
    # From the keyboard: an arrow takes the focus and opens with Enter.
    arrow = page.locator(".map-link").first
    arrow.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Flecha seleccionada")).to_be_visible()
    expect(page.locator(".map-said").first).to_contain_text("[Demo]")
    expect(arrow).to_have_attribute("aria-pressed", "true")

    # A face shows what that speaker says and hears; clicking the background lets go.
    page.get_by_role("button", name=re.compile(r"^Miren: ver")).click()
    expect(page.get_by_role("heading", name="Lo que dice")).to_be_visible()
    page.locator(".map-drawing").click(position={"x": 8, "y": 8})
    expect(page.get_by_role("heading", name="Elige una flecha o una cara")).to_be_visible()


def test_faces_move_and_the_map_zooms(app_page, server):
    page = app_page
    open_map(page, server)
    box = page.locator(".map-node-box").nth(1)
    before = float(box.get_attribute("x"))
    face = page.get_by_role("button", name=re.compile(r"^Miren: ver"))
    bounds = face.bounding_box()
    page.mouse.move(bounds["x"] + bounds["width"] / 2, bounds["y"] + 20)
    page.mouse.down()
    page.mouse.move(bounds["x"] + bounds["width"] / 2 + 80, bounds["y"] + 60, steps=5)
    page.mouse.up()
    assert float(box.get_attribute("x")) > before
    # Dragging is not a click: nothing is selected.
    expect(page.get_by_role("heading", name="Elige una flecha o una cara")).to_be_visible()

    drawing = page.locator(".map-drawing")
    whole = drawing.get_attribute("viewBox")
    page.get_by_role("button", name="+ Acercar").click()
    expect(drawing).not_to_have_attribute("viewBox", whole)
    page.get_by_role("button", name="Encajar").click()
    expect(drawing).to_have_attribute("viewBox", whole)
    # The face stays where it was put, after the redraws.
    assert float(page.locator(".map-node-box").nth(1).get_attribute("x")) > before
