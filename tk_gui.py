from datetime import datetime
import subprocess
import platform
import random
import time
import socket
import threading
import tkinter as tk
from tkinter import scrolledtext
from playwright.sync_api import sync_playwright
from chrome import open_chrome_debug


BG        = "#0f1117"
BG2       = "#152455"
BG3       = "#22263a"
ACCENT    = "#7c6ef7"
ACCENT2   = "#5b4fd4"
SUCCESS   = "#22c55e"
WARNING   = "#f59e0b"
DANGER    = "#ef4444"
TEXT      = "#e2e8f0"
TEXT_DIM  = "#64748b"
BORDER    = "#2e3347"


class StopBotException(Exception):
    pass

def kill_chrome():
    system = platform.system()
    if system == "Windows":
        subprocess.call("taskkill /f /im chrome.exe", shell=True)
    elif system == "Darwin":
        subprocess.call("pkill -f 'Google Chrome'", shell=True)
    else:
        subprocess.call("pkill -f chrome", shell=True)

def is_chrome_running(port: int) -> bool:
    try:
        with socket.create_connection(("localhost", port), timeout=1):
            return True
    except OSError:
        return False


def login_page(page, email, password):
    page.wait_for_selector("#loginBtn", timeout=10000)
    page.locator("#loginBtn").first.click()
    page.wait_for_selector('input[name="email"]', timeout=10000)
    page.fill('input[name="email"]', email)
    page.fill('input[name="password"]', password)
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")


def countdown(target_time: str, log, check_pause, check_stop):
    fmt = "%H:%M:%S" if len(target_time) > 5 else "%H:%M"
    now = datetime.now()
    target = datetime.strptime(target_time, fmt).replace(
        year=now.year, month=now.month, day=now.day
    )
    seconds = int((target - now).total_seconds())
    if seconds <= 0:
        return
    log(f"Waiting until {target_time} ({seconds} seconds)")
    for i in range(seconds, 0, -1):
        check_stop()
        check_pause()
        if i % 10 == 0:
            log(f"{i} seconds remaining")
        time.sleep(1)


def click_buy_now(page, timeout: int = 30):
    page.wait_for_selector("#buttonWrapper button.btn-atk-primary", timeout=timeout * 1000)
    page.locator("#buttonWrapper button.btn-atk-primary").click()


def fill_member_code(page, code: str, log):
    if not code:
        return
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
    raise Exception(f"Zone not found: {zone}")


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
        raise Exception(f"Not enough seats: got {clicked}/{count}")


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
            timeout=timeout * 1000  # แก้ 100000 -> 1000
        )
    except Exception:
        pass
    if page.locator("img[src*='ticket_error']").count() > 0:
        return False
    return True


def run_bot(config, log, check_pause, check_stop, pause):
    email       = config["email"]
    password    = config["password"]
    url         = config["url"]
    zone        = config["zone"]
    port        = int(config["port"])
    count       = int(config["count"])
    target_time = config["time"]
    member_code  = config["member"]

    try:
        if not is_chrome_running(port):
            log("Opening Chrome...")
            open_chrome_debug(url=url, port=port)
            time.sleep(3)
        else:
            log("Chrome already running")

        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://localhost:{port}")
            context = browser.contexts[0]
            page = context.pages[0]

            if url not in page.url:
                page.goto(url)
            page.wait_for_load_state("networkidle")

            if page.locator("#loginBtn").first.is_visible():
                log("Logging in...")
                login_page(page, email, password)
                log("Login success")

            if target_time:
                countdown(target_time, log, check_pause, check_stop)

            retry = 0
            while True:
                check_stop()
                check_pause()
                try:
                    log(f"Retry #{retry} — click BUY NOW")
                    click_buy_now(page, timeout=30)
                    fill_member_code(page, member_code, log) 
                    click_zone(page, zone=zone)
                    page.wait_for_load_state("networkidle")
                    click_available_seat(page, count=count)
                    check_consent(page)
                    click_booking(page)

                    if wait_for_result(page, timeout=100):
                        log("Complete")
                        break
                    else:
                        log("Ticket error — retry")
                        pause()
                        page.goto(url)
                        page.wait_for_load_state("networkidle")
                        retry += 1

                except StopBotException:
                    raise
                except Exception as e:
                    retry += 1
                    log(f"Error: {e} — retry #{retry}")
                    page.goto(url)
                    page.wait_for_load_state("networkidle")

    except StopBotException:
        log("Bot stopped")
    except Exception as e:
        log(f"Fatal error: {e}")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Allticket Bot")
        self.geometry("520x680")
        self.resizable(False, False)
        self.configure(bg=BG)
        self._paused = False
        self._stopped = False
        self._build_ui()
        self.lift()
        self.focus_force()

    def _build_ui(self):
        header = tk.Frame(self, bg=BG2, pady=12)
        header.pack(fill="x")
        tk.Label(header, text="ALLTICKET BOT", bg=BG2, fg=ACCENT,
                 font=("Courier", 14, "bold"), padx=16).pack(side="left")
        tk.Label(header, text="v1.0", bg=BG2, fg=TEXT_DIM,
                 font=("Courier", 9), padx=8).pack(side="right")

        tk.Frame(self, bg=ACCENT, height=2).pack(fill="x")

        fields_frame = tk.Frame(self, bg=BG, padx=16, pady=12)
        fields_frame.pack(fill="x")

        fields = [
            ("Email",    "bluebus.boss@gmail.com"),
            ("Password", "boss1234"),
            ("URL",      "https://www.allticket.com/event/2026&TEAMCONCERTTOURINBANGKOK"),
            ("Zone",     "B"),
            ("Count",    "1"),
            ("Port",     "9222"),
            ("Time",     ""),
            ("Member",   ""),
        ]

        self.entries = {}
        for label, default in fields:
            row = tk.Frame(fields_frame, bg=BG, pady=3)
            row.pack(fill="x")
            tk.Label(row, text=label.upper(), bg=BG, fg=TEXT_DIM,
                     font=("Courier", 8, "bold"), width=10, anchor="w").pack(side="left")
            entry = tk.Entry(row, bg=BG3, fg=TEXT, insertbackground=ACCENT,
                             relief="flat", bd=0, font=("Courier", 10),
                             highlightthickness=1, highlightbackground=BORDER,
                             highlightcolor=ACCENT)
            entry.insert(0, default)
            entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(4, 0))
            entry.bind("<Button-1>", lambda e, en=entry: en.focus_set())
            if label == "Password":
                entry.config(show="*")
            self.entries[label.lower()] = entry

        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=16, pady=4)

        btn_row = tk.Frame(self, bg=BG, padx=16, pady=8)
        btn_row.pack(fill="x")

        self.btn_start = tk.Button(btn_row, text="START", bg=ACCENT, fg="white",
                                   activebackground=ACCENT2, activeforeground="white",
                                   font=("Courier", 10, "bold"), relief="flat", bd=0,
                                   padx=16, pady=8, cursor="hand2", command=self._start)
        self.btn_start.pack(side="left", padx=(0, 6))

        self.btn_pause = tk.Button(btn_row, text="PAUSE", bg=BG3, fg=WARNING,
                                   activebackground=BORDER, activeforeground=WARNING,
                                   font=("Courier", 10, "bold"), relief="flat", bd=0,
                                   padx=16, pady=8, cursor="hand2", state="disabled",
                                   command=self._pause)
        self.btn_pause.pack(side="left", padx=6)

        self.btn_stop = tk.Button(btn_row, text="STOP", bg=BG3, fg=DANGER,
                                  activebackground=BORDER, activeforeground=DANGER,
                                  font=("Courier", 10, "bold"), relief="flat", bd=0,
                                  padx=16, pady=8, cursor="hand2", state="disabled",
                                  command=self._stop)
        self.btn_stop.pack(side="left", padx=6)

        log_header = tk.Frame(self, bg=BG, padx=16)
        log_header.pack(fill="x")
        tk.Label(log_header, text="LOG", bg=BG, fg=TEXT_DIM,
                 font=("Courier", 8, "bold")).pack(side="left")

        log_frame = tk.Frame(self, bg=BORDER, padx=1, pady=1)
        log_frame.pack(fill="both", expand=True, padx=16, pady=(4, 16))

        self.log_box = scrolledtext.ScrolledText(log_frame, bg=BG2, fg=TEXT,
                                                  font=("Courier", 9), relief="flat",
                                                  bd=0, state="disabled",
                                                  insertbackground=ACCENT)
        self.log_box.pack(fill="both", expand=True)
        self.log_box.tag_config("error",   foreground=DANGER)
        self.log_box.tag_config("success", foreground=SUCCESS)
        self.log_box.tag_config("warn",    foreground=WARNING)
        self.log_box.tag_config("dim",     foreground=TEXT_DIM)

    def _log(self, msg: str):
        self.log_box.config(state="normal")
        ts = datetime.now().strftime("%H:%M:%S")
        tag = None
        if "error" in msg.lower() or "fatal" in msg.lower():
            tag = "error"
        elif "complete" in msg.lower() or "success" in msg.lower():
            tag = "success"
        elif "retry" in msg.lower() or "ticket error" in msg.lower():
            tag = "warn"
        elif "---" in msg:
            tag = "dim"
        self.log_box.insert("end", f"{ts}  {msg}\n", tag or "")
        self.log_box.see("end")
        self.log_box.config(state="disabled")

    def _start(self):
        self._paused = False
        self._stopped = False
        self.btn_start.config(state="disabled", bg=BG3, fg=TEXT_DIM)
        self.btn_pause.config(state="normal", fg=WARNING)
        self.btn_stop.config(state="normal")
        self._log("--- Start ---")
        config = {k: v.get() for k, v in self.entries.items()}
        thread = threading.Thread(target=self._run_thread, args=(config,), daemon=True)
        thread.start()

    def _pause(self):
        self._paused = not self._paused
        if self._paused:
            self.btn_pause.config(text="RESUME", fg=SUCCESS)
            self._log("--- Paused ---")
        else:
            self.btn_pause.config(text="PAUSE", fg=WARNING)
            self._log("--- Resumed ---")

    def _stop(self):
        self._stopped = True
        self._paused = False
        self._log("--- Stopping ---")
        self._reset_buttons()

    def _reset_buttons(self):
        self.btn_start.config(state="normal", bg=ACCENT, fg="white")
        self.btn_pause.config(state="disabled", text="PAUSE", fg=WARNING)
        self.btn_stop.config(state="disabled")

    def _check_pause(self):
        while self._paused:
            time.sleep(0.3)

    def _check_stop(self):
        if self._stopped:
            raise StopBotException()

    def _run_thread(self, config):
        run_bot(config, self._log, self._check_pause, self._check_stop, self._pause)
        self.after(0, self._reset_buttons)


if __name__ == "__main__":
    kill_chrome()
    App().mainloop()