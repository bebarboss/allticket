from datetime import datetime
import time
import socket
import subprocess
import platform
from tqdm import tqdm
from playwright.sync_api import sync_playwright
from chrome import open_chrome_debug

EMAIL = "bluebus.boss@gmail.com"
PASSWORD = "boss1234"
MEMBER_CODE = "NARAFEST2026"
URL = "https://www.allticket.com/event/NaraFest2026"
PORT = 9222
Zone = "PRE"


def is_chrome_running(port: int) -> bool:
    try:
        with socket.create_connection(("localhost", port), timeout=1):
            return True
    except OSError:
        return False
    
def kill_chrome():
    system = platform.system()
    if system == "Windows":
        subprocess.call("taskkill /f /im chrome.exe", shell=True)
    elif system == "Darwin":
        subprocess.call("pkill -f 'Google Chrome'", shell=True)
    else:
        subprocess.call("pkill -f chrome", shell=True)


def login_page(page):
    page.wait_for_selector("#loginBtn", timeout=10000)
    page.locator("#loginBtn").first.click()
    page.wait_for_selector('input[name="email"]', timeout=10000)
    page.fill('input[name="email"]', EMAIL)
    page.fill('input[name="password"]', PASSWORD)
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")


def countdown(target_time: str):
    fmt = "%H:%M:%S" if len(target_time) > 5 else "%H:%M"
    now = datetime.now()
    target = datetime.strptime(target_time, fmt).replace(
        year=now.year, month=now.month, day=now.day
    )
    seconds = int((target - now).total_seconds())
    if seconds <= 0:
        return
    for _ in tqdm(range(seconds), bar_format="{n_fmt}/{total_fmt}s |{bar}|"):
        time.sleep(1)


def click_buy_now(page, timeout: int = 30):
    page.wait_for_selector("#buttonWrapper button.btn-atk-primary", timeout=timeout * 1000)
    page.locator("#buttonWrapper button.btn-atk-primary").click()

def fill_member_code(page, code: str, log):
    try:
        page.wait_for_selector("#memberCode", timeout=5000)
        page.fill("#memberCode", code)
        page.keyboard.press("Enter")
        page.wait_for_load_state("networkidle")
        log(f"Member code filled: {code}")
    except Exception:
        pass

def click_zone(page, zone: str):
    page.wait_for_selector("button.btn-outline-info", timeout=15000)
    page.locator("button.btn-outline-info").click()
    page.wait_for_selector(".seat-ava .badge", timeout=15000)
    badges = page.locator(".seat-ava .badge")
    for i in range(badges.count()):
        if badges.nth(i).text_content().strip() == zone:
            badges.nth(i).click()
            page.wait_for_load_state("networkidle")
            return
    raise Exception(f"ไม่พบ zone {zone}")


def click_available_seat(page, count: int = 1):
    page.wait_for_selector("svg.seat.available", timeout=10000)
    seats = page.locator("svg.seat.available")
    clicked = 0
    for i in range(seats.count()):
        if clicked >= count:
            break
        seats.nth(i).click()
        time.sleep(0.3)
        clicked += 1
    if clicked < count:
        raise Exception(f"ที่นั่งว่างไม่พอ ได้ {clicked}/{count}")


def check_consent(page):
    try:
        page.wait_for_selector(".event_consent input[type='checkbox']", timeout=3000)
        checkboxes = page.locator(".event_consent input[type='checkbox']")
        for i in range(checkboxes.count()):
            cb = checkboxes.nth(i)
            if not cb.is_checked():
                cb.click()
    except Exception:
        pass


def click_booking(page):
    page.wait_for_selector("button.btn-book", timeout=10000)
    page.locator("button.btn-book").click()
    page.wait_for_load_state("networkidle")

def wait_for_result(page, timeout: int = 10) -> bool:
    try:
        page.wait_for_selector(
            "img[src*='ticket_error'], .sub-heading.with-icon",
            timeout=timeout * 100000
        )
    except Exception:
        pass

    if page.locator("img[src*='ticket_error']").count() > 0:
        return False
    return True


kill_chrome()
if not is_chrome_running(PORT):
    open_chrome_debug(url=URL, port=PORT)
    time.sleep(3)

with sync_playwright() as p:
    
    browser = p.chromium.connect_over_cdp(f"http://localhost:{PORT}")
    context = browser.contexts[0]
    page = context.pages[0]

    if URL not in page.url:
        page.goto(URL)

    page.wait_for_load_state("networkidle")

    if page.locator("#loginBtn").first.is_visible():
        login_page(page)

    # countdown("16:00")

    while True:
        try:
            click_buy_now(page, timeout=30)
            fill_member_code(page, MEMBER_CODE, log=print)
            click_zone(page, zone=Zone)
            page.wait_for_load_state("networkidle")
            click_available_seat(page, count=1)
            check_consent(page)
            click_booking(page)
            page.wait_for_load_state("networkidle")

            if wait_for_result(page, timeout=10):
                print("success")
                break
            else:
                print("error — retry")
                page.goto(URL)
                page.wait_for_load_state("networkidle")

        except Exception as e:
            print(f"error: {e} — retry...")
            page.goto(URL)
            page.wait_for_load_state("networkidle")

    input("Press Enter to close...")