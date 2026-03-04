"""
Facebook Auto Login Service
- Input: number of Chrome windows, base profile name, duration, headless, launch
- Reads accounts from accounts.json and loops them across windows
- Each window uses its own isolated Chrome profile
- Chrome stays open after the script ends (detach=True)
"""

import json
import os
import sys
import time
import threading

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    WebDriverException,
)

# 
ACCOUNTS_FILE = "accounts.json"
PROFILES_DIR  = "ChromeProfiles"
FACEBOOK_URL  = "https://www.facebook.com"
# 


#  Helpers 

def banner():
    print()
    print("=" * 55)
    print("         Facebook Auto Login Service")
    print("=" * 55)
    print()


def prompt_int(message: str, default: int, lo: int, hi: int) -> int:
    while True:
        raw = input(message).strip()
        if raw == "":
            return default
        if raw.isdigit():
            value = int(raw)
            if lo <= value <= hi:
                return value
        print(f"  Please enter a number between {lo} and {hi}.")


def prompt_str(message: str, default: str) -> str:
    raw = input(message).strip()
    return raw if raw else default


def prompt_bool(message: str, default: bool) -> bool:
    while True:
        raw = input(message).strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("  Please enter y or n.")


#  Load accounts.json 

def load_accounts() -> list[dict]:
    if not os.path.exists(ACCOUNTS_FILE):
        sample = [
            {"email": "your_email1@example.com", "password": "your_password1"},
            {"email": "your_email2@example.com", "password": "your_password2"},
            {"email": "your_email3@example.com", "password": "your_password3"},
        ]
        with open(ACCOUNTS_FILE, "w", encoding="utf-8") as f:
            json.dump(sample, f, indent=2)
        print(f"[INFO] '{ACCOUNTS_FILE}' created. Fill in real credentials and restart.")
        sys.exit(0)

    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as e:
            print(f"[ERROR] Cannot parse '{ACCOUNTS_FILE}': {e}")
            sys.exit(1)

    if not isinstance(data, list) or not data:
        print(f"[ERROR] '{ACCOUNTS_FILE}' must be a non-empty JSON array.")
        sys.exit(1)

    for i, acc in enumerate(data):
        if "email" not in acc or "password" not in acc:
            print(f"[ERROR] Account #{i+1} missing 'email' or 'password'.")
            sys.exit(1)

    return data


#  Login worker 

def login_worker(
    index: int,
    account: dict,
    profile_path: str,
    headless: bool,
    duration: int,
    results: dict,
):
    label = f"[Window {index + 1} | {account['email']}]"
    try:
        options = Options()
        options.add_argument(f"--user-data-dir={profile_path}")
        options.add_argument("--profile-directory=Default")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-notifications")
        options.add_argument("--disable-popup-blocking")
        options.add_argument("--log-level=3")
        options.add_experimental_option("excludeSwitches", ["enable-logging"])
        options.add_experimental_option("detach", True)
        if headless:
            options.add_argument("--headless=new")
            options.add_argument("--window-size=1280,900")

        driver = webdriver.Chrome(options=options)
        wait = WebDriverWait(driver, 20)

        print(f"{label} Opening Facebook ...")
        driver.get(FACEBOOK_URL)

        # Check if already logged in
        already_in = False
        try:
            wait.until(EC.any_of(
                EC.presence_of_element_located((By.ID, "email")),
                EC.url_contains("home"),
            ))
            try:
                driver.find_element(By.ID, "email")
            except NoSuchElementException:
                already_in = True
        except TimeoutException:
            pass

        if already_in:
            print(f"{label} Already logged in - skipping login step.")
        else:
            try:
                email_el = wait.until(EC.visibility_of_element_located((By.ID, "email")))
                email_el.clear()
                email_el.send_keys(account["email"])

                pass_el = driver.find_element(By.ID, "pass")
                pass_el.clear()
                pass_el.send_keys(account["password"])

                driver.find_element(By.NAME, "login").click()
                print(f"{label} Credentials submitted, waiting ...")

                try:
                    wait.until(EC.url_changes(FACEBOOK_URL + "/login"))
                except TimeoutException:
                    pass

                time.sleep(3)
                url = driver.current_url
                if "checkpoint" in url or "two_step" in url or "login" in url:
                    print(f"{label} Checkpoint / 2FA required - act in the browser.")
                else:
                    print(f"{label} Logged in successfully.")

            except (TimeoutException, NoSuchElementException) as exc:
                print(f"{label} Login form not found: {exc}")
                results[index] = "FORM_NOT_FOUND"
                return

        if duration > 0:
            print(f"{label} Keeping browser open for {duration}s ...")
            time.sleep(duration)

        print(f"{label} Done - browser left open.")
        results[index] = "OK"

    except WebDriverException as exc:
        print(f"{label} WebDriver error: {exc.msg if hasattr(exc, 'msg') else exc}")
        results[index] = "WEBDRIVER_ERROR"
    except Exception as exc:
        print(f"{label} Error: {exc}")
        results[index] = "ERROR"


#  Main 

def main():
    banner()

    # 1. Load accounts
    accounts = load_accounts()
    print(f"[INFO] Loaded {len(accounts)} account(s) from '{ACCOUNTS_FILE}'\n")

    # 2. Prompts
    num_windows = prompt_int(
        "How many Chrome windows do you want to open? (1-10, default 3): ",
        default=3, lo=1, hi=10,
    )

    base_profile = prompt_str(
        "Base profile name (press Enter for 'FacebookProfile'): ",
        default="FacebookProfile",
    )

    duration = prompt_int(
        "How many seconds to keep each browser open? (0-3600, default 30, 0=instant): ",
        default=30, lo=0, hi=3600,
    )

    headless = prompt_bool(
        "Run in headless mode (no visible windows)? [y/N]: ",
        default=False,
    )

    launch = prompt_bool(
        "Launch now? [Y/n]: ",
        default=True,
    )

    if not launch:
        print("\n[INFO] Aborted.")
        return

    # 3. Summary
    print()
    print("-" * 55)
    print(f"  Windows  : {num_windows}")
    print(f"  Profile  : {base_profile}_<N>  (in ./{PROFILES_DIR}/)")
    print(f"  Duration : {duration}s per window")
    print(f"  Headless : {'Yes' if headless else 'No'}")
    print(f"  Accounts : cycling across {len(accounts)} account(s)")
    for i in range(num_windows):
        acc = accounts[i % len(accounts)]
        print(f"    Window {i+1} -> {acc['email']}")
    print("-" * 55)
    print()

    # 4. Create profiles root dir
    os.makedirs(PROFILES_DIR, exist_ok=True)

    # 5. Launch threads
    results: dict[int, str] = {}
    threads: list[threading.Thread] = []

    for i in range(num_windows):
        account = accounts[i % len(accounts)]
        profile_path = os.path.abspath(
            os.path.join(PROFILES_DIR, f"{base_profile}_{i + 1}")
        )
        t = threading.Thread(
            target=login_worker,
            args=(i, account, profile_path, headless, duration, results),
            daemon=True,
            name=f"window-{i + 1}",
        )
        threads.append(t)

    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # 6. Result summary
    print()
    print("=" * 55)
    ok = sum(1 for v in results.values() if v == "OK")
    print(f"  Done - {ok}/{num_windows} session(s) completed successfully.")
    print("=" * 55)
    print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[INFO] Interrupted.")
        sys.exit(0)
