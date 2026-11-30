# Guide: Playwright DOM Extraction & Page Driving

This reference guide provides standard Playwright locator schemas and timing sequences for headlessly driving Liferay DXP.

---

## 1. DXP Administrative Login Sequence

Always log in using standard credentials loaded securely via the shared `lda.env` library:

```python
from playwright.sync_api import sync_playwright

def login_dxp(page, host, username, password):
    page.goto(f"{host}/c/portal/login")
    # Target the login portlet's own fields: a bare button[type='submit'] matches the
    # search bar's button first, and the login silently never happens.
    page.locator("#_com_liferay_login_web_portlet_LoginPortlet_login").fill(username)
    page.locator("#_com_liferay_login_web_portlet_LoginPortlet_password").fill(password)
    page.locator('button[id*="LoginPortlet_"][type="submit"]').first.click()
    # Fails fast if the login did not work, instead of continuing as Guest.
    page.wait_for_selector("body.signed-in", timeout=20000)
    page.wait_for_load_state("networkidle")
```

---

## 2. Overwriting Duplication Modal ("Manage Existing Items")

If an asset (like a Stylebook or fragment set) already exists, DXP pops open an overwrite modal overlay. Handle it cleanly using this language-independent value selector:

```python
def handle_overwrite_modal(page):
    # Wait for duplication modal to appear on-screen
    if page.locator(".modal-dialog").is_visible():
        # Select overwrite radio option
        page.locator("input[value='overwrite']").click()
        # Click the submit/Save button
        page.locator(".modal-footer button:has-text('Save')").click()
        # Wait for dialog and backdrop to fade out completely
        page.locator(".modal-dialog").wait_for(state="hidden")
        page.locator(".modal-backdrop").wait_for(state="hidden")
        page.wait_for_timeout(1000) # safety pause
```
