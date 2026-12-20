import type { Locator, Page } from "@playwright/test";

/**
 * Helpers for the recorded walkthroughs (`npm run demos`). They only slow things down and label
 * the screen so a person watching the GIF can follow; they never change what the app does.
 */

/** A short wait so the viewer can read the screen before the next step. */
export async function beat(page: Page, ms = 900): Promise<void> {
  await page.waitForTimeout(ms);
}

/** Types like a person would, one key at a time. */
export async function typeSlowly(field: Locator, text: string, delay = 35): Promise<void> {
  await field.click();
  await field.pressSequentially(text, { delay });
}

/** Shows a small caption in the bottom-right corner describing the current step. */
export async function caption(page: Page, text: string): Promise<void> {
  await page.evaluate((value) => {
    const id = "demo-caption";
    let box = document.getElementById(id);
    if (!box) {
      box = document.createElement("div");
      box.id = id;
      box.setAttribute("aria-hidden", "true");
      Object.assign(box.style, {
        position: "fixed",
        right: "16px",
        bottom: "16px",
        zIndex: "2147483647",
        maxWidth: "460px",
        padding: "8px 14px",
        borderRadius: "8px",
        background: "rgba(17, 24, 39, 0.88)",
        color: "#fff",
        font: "600 15px/1.35 system-ui, sans-serif",
        boxShadow: "0 4px 14px rgba(0,0,0,.25)",
        pointerEvents: "none",
      });
      document.body.appendChild(box);
    }
    box.textContent = value;
  }, text);
}

/** Scrolls an element to the middle of the viewport with a smooth movement. */
export async function scrollTo(target: Locator): Promise<void> {
  await target.evaluate((element) => element.scrollIntoView({ behavior: "smooth", block: "center" }));
  await target.page().waitForTimeout(700);
}

/** Opens a page and waits until the main heading is on screen. */
export async function open(page: Page, path: string): Promise<void> {
  await page.goto(path);
  await page.getByRole("heading", { level: 1 }).first().waitFor();
}
