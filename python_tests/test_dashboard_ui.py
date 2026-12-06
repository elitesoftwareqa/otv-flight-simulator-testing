"""Real browser tests for the dashboard, using Playwright.

Unlike test_dashboard_routes.py, these actually open the page in a real
(headless) browser, click the real buttons, and check what the DOM shows -
testing the HTML/JS itself, not just the Flask routes behind it.
"""

import pytest
from playwright.sync_api import expect


def test_page_loads_with_all_three_sections(page, dashboard_server):
    """
    Priority: P1 - confirms the page actually renders its layout.

    Entry: load the dashboard's real root page in a real browser.

    Exit: the Program, Database, and Tests section headings are all
    visible on the page.
    """
    page.goto(dashboard_server)

    expect(page.get_by_text("Program", exact=True)).to_be_visible()
    expect(page.get_by_text("Database", exact=True)).to_be_visible()
    expect(page.get_by_text("Tests", exact=True)).to_be_visible()


def test_clicking_fuel_check_shows_ran_ok(page, dashboard_server):
    """
    Priority: P0 - proves a module button actually works end to end: real
    click, real fetch, real backend call, real DOM update.

    Entry: load the dashboard, click the "Fuel" check button.

    Exit: the program status badge updates to show the fuel check ran
    successfully, and the real output text appears in the output panel.
    """
    page.goto(dashboard_server)

    page.locator('button[data-module="fuel"]').click()

    status = page.locator("#preparation-status")
    expect(status).to_contain_text("RAN OK", timeout=15000)
    expect(page.locator("#preparation-output")).to_contain_text("Fuel check: PASS")


def test_clicking_full_mission_populates_database_table(page, dashboard_server):
    """
    Priority: P0 - proves the whole chain works together: running the
    mission through the real UI actually ends up populating the real
    database table shown on the same page.

    Entry: load the dashboard, click "Full Mission".

    Exit: the program status badge shows success, and the database
    section's row count updates to show real rows (not "0 rows" or the
    "no telemetry.db yet" message).
    """
    page.goto(dashboard_server)

    page.locator('button[data-module="full"]').click()

    status = page.locator("#full-status")
    expect(status).to_contain_text("RAN OK", timeout=15000)

    row_count = page.locator("#db-row-count")
    expect(row_count).to_be_visible(timeout=15000)
    expect(row_count).to_contain_text("rows")
    expect(row_count).not_to_contain_text("0 rows")

    expect(page.locator("#db-output table")).to_be_visible()


def test_clicking_negative_test_shows_expected_failure(page, dashboard_server):
    """
    Priority: P0 - the page must show a successful negative test as an
    expected failure.

    Entry: load the dashboard and click "Empty fuel".

    Exit: the badge says FAILED (expected) and the output shows the fault.
    """
    page.goto(dashboard_server)

    page.locator('button[data-negative-check="fuel"]').click()

    expect(page.locator("#preparation-status")).to_contain_text("FAILED (expected)", timeout=15000)
    expect(page.locator("#preparation-output")).to_contain_text("Fuel check: FAIL")


def test_typing_empty_fuel_shows_refused(page, dashboard_server):
    """
    Priority: P0 - the custom form must send what was typed.

    Entry: type 0 into Fuel level, choose Fuel check, click Run custom.

    Exit: the badge says REFUSED and the output shows the failed check.
    """
    page.goto(dashboard_server)

    page.locator("#custom-fuelLevel").fill("0")
    page.locator("#custom-module").select_option("fuel")
    page.locator("#custom-run").click()

    expect(page.locator("#custom-status")).to_contain_text("REFUSED", timeout=15000)
    expect(page.locator("#custom-output")).to_contain_text("Fuel check: FAIL")


def test_menu_stays_on_every_page(page, dashboard_server):
    """
    Priority: P1 - the left menu must be available wherever you are.

    Entry: load the dashboard, then click each menu item in turn.

    Exit: after every click the menu is still visible and the clicked item
    is marked as the current page.
    """
    page.goto(dashboard_server)
    menu = page.locator(".side-menu")

    for url in ["/docs/design", "/docs/test-plan", "/docs/tests", "/"]:
        menu.locator(f'a[href="{url}"]').click()

        expect(menu).to_be_visible()
        expect(menu.locator('a[aria-current="page"]')).to_have_attribute("href", url)


def test_links_go_from_dashboard_to_tests_and_back(page, dashboard_server):
    """
    Priority: P1 - the two-way links must work in a real browser.

    Entry: click "View related tests" under Empty fuel, then the link back.

    Exit: the list shows only related tests, and the link returns to the
    Empty fuel control.
    """
    page.goto(dashboard_server)
    page.locator('a[href="/docs/tests?control=neg-fuel"]').click()

    expect(page.locator("#scope-name")).to_have_text("Empty fuel")
    expect(page.get_by_text("HasFuel.FalseWhenTankIsEmpty")).to_be_visible()
    expect(page.get_by_text("CheckPower.ReturnsTrueWhenPowerIsOnline")).to_be_hidden()

    page.locator('#rows a[href="/#control-neg-fuel"]:visible').first.click()

    expect(page).to_have_url(dashboard_server + "/#control-neg-fuel")
    expect(page.locator("#control-neg-fuel")).to_be_in_viewport()


@pytest.mark.parametrize(
    "button, section",
    [("fuel", "preparation"), ("flight", "flight"), ("deployment", "deployment"), ("full", "full")],
)
def test_each_section_shows_its_own_result(page, dashboard_server, button, section):
    """
    Priority: P1 - a result must appear in the section that was clicked.

    Entry: load the dashboard and click one section's run button.

    Exit: that section shows RAN OK, and the other sections stay empty.
    """
    page.goto(dashboard_server)

    page.locator(f'button[data-module="{button}"]').click()

    expect(page.locator(f"#{section}-status")).to_contain_text("RAN OK", timeout=15000)
    for other in {"preparation", "flight", "deployment", "full"} - {section}:
        expect(page.locator(f"#{other}-output")).to_have_text("No run yet.")


def test_flowchart_is_horizontal_and_jumps_to_sections(page, dashboard_server):
    """
    Priority: P2 - the mission flow must read left to right and link to each section.

    Entry: load the dashboard, then click the Deployment box in the flowchart.

    Exit: the four boxes share one row in order, and Deployment scrolls into view.
    """
    page.goto(dashboard_server)
    boxes = [page.locator(".flow li").nth(i).bounding_box() for i in range(4)]

    assert len({round(box["y"]) for box in boxes}) == 1
    assert [box["x"] for box in boxes] == sorted(box["x"] for box in boxes)

    page.locator('.flow a[href="/#section-deployment"]').click()

    expect(page.locator("#section-deployment")).to_be_in_viewport()


def test_flowchart_is_always_present(page, dashboard_server):
    """
    Priority: P1 - the mission flow stays visible on every page and while scrolling.

    Entry: load each page and scroll to the bottom.

    Exit: the flowchart is still on screen.
    """
    for url in ["/", "/docs/design", "/docs/test-plan", "/docs/tests", "/docs/traceability"]:
        page.goto(dashboard_server + url)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_function("window.scrollY > 0")

        expect(page.locator(".flow-bar")).to_be_in_viewport()


def test_menu_logo_loads_on_every_page(page, dashboard_server):
    """
    Priority: P2 - the logo must appear, not a broken image.

    Entry: load each page.

    Exit: the menu logo is visible and the image file actually loaded.
    """
    for url in ["/", "/docs/design", "/docs/tests", "/docs/traceability"]:
        page.goto(dashboard_server + url)
        logo = page.locator(".menu-logo")

        expect(logo).to_be_visible()
        assert logo.evaluate("image => image.complete && image.naturalWidth > 0")


@pytest.mark.parametrize("control, label", [("cpp", "CMake + CTest"), ("python", "pytest")])
def test_links_from_tool_names_to_their_tests(page, dashboard_server, control, label):
    """
    Priority: P2 - each tool name leads to that tool's test cases.

    Entry: the dashboard's status table and panel heading.

    Exit: both link to the filtered test list, and clicking opens it.
    """
    page.goto(dashboard_server)
    links = page.locator(f'a.tool-link[href="/docs/tests?control={control}"]')
    expect(links).to_have_count(2)

    links.first.click()

    expect(page.locator("#scope-name")).to_have_text(label)


def test_scenario_and_emulator_buttons_show_telemetry(page, dashboard_server):
    """
    Priority: P1 - a scenario and an emulated fault must show their telemetry.

    Entry: run the power-loss scenario, then a disconnected power sensor.

    Exit: both end as expected, and the monitor names the fault.
    """
    page.goto(dashboard_server)
    page.locator('button[data-key="power-loss"]').click()
    expect(page.locator("#scenario-status")).to_contain_text("AS EXPECTED", timeout=20000)
    expect(page.locator("#telemetry-view")).to_contain_text("Failed (40)")

    page.locator("#emulator-mode").select_option("disconnected")
    page.locator("#emulator-run").click()

    expect(page.locator("#telemetry-view")).to_contain_text("sensor disconnected", timeout=20000)
    expect(page.locator("#telemetry-view svg")).to_contain_text("FAILED at 50")


def test_type_button_labels_tests_and_results_label_runs(page, dashboard_server):
    """
    Priority: P2 - test counts and run counts must not look like a mismatch.

    Entry: click the Regression type button.

    Exit: the button shows the test count, and the result shows tests and runs.
    """
    page.goto(dashboard_server)
    button = page.locator('button[data-type="regression"]')
    expect(button).to_have_text("Regression (4 tests)")

    button.click()

    expect(page.locator("#type-status")).to_contain_text("regression: PASS (4 tests, 4 runs passed, 0 failed)", timeout=60000)


def test_help_links_lead_to_real_dashboard_sections(page, dashboard_server):
    """
    Priority: P1 - no link in the help page may lead nowhere.

    Entry: every link in the help text, then a click on one of them.

    Exit: each target page loads and has the named section, and the click
    scrolls that section into view.
    """
    page.goto(dashboard_server + "/docs/help")
    links = {a.get_attribute("href") for a in page.locator("main a").all()}
    assert len(links) >= 12

    for link in sorted(links):
        path, _, anchor = link.partition("#")
        assert page.goto(dashboard_server + path).status == 200, link
        if anchor:
            expect(page.locator(f"#{anchor}"), link).to_have_count(1)

    page.goto(dashboard_server + "/docs/help")
    page.locator('main a[href="/#section-history"]').first.click()

    expect(page.locator("#section-history")).to_be_in_viewport()
