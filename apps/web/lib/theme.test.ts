import { afterEach, describe, expect, it } from "vitest";
import { readPreference, resolveTheme, setPreference, THEME_STORAGE_KEY, themeScript } from "./theme";

afterEach(() => {
  window.localStorage.clear();
  delete document.documentElement.dataset.theme;
});

describe("theme", () => {
  it("resolves system to the OS preference and keeps explicit choices", () => {
    expect(resolveTheme("system", true)).toBe("dark");
    expect(resolveTheme("system", false)).toBe("light");
    expect(resolveTheme("light", true)).toBe("light");
    expect(resolveTheme("dark", false)).toBe("dark");
  });

  it("stores an explicit choice and forgets it for system", () => {
    setPreference("dark");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(readPreference()).toBe("dark");
    setPreference("system");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBeNull();
    expect(readPreference()).toBe("system");
  });

  it("ignores unknown stored values", () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "<script>");
    expect(readPreference()).toBe("system");
  });

  it("applies the stored theme from the inline script", () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    new Function(themeScript)();
    expect(document.documentElement.dataset.theme).toBe("dark");
    window.localStorage.setItem(THEME_STORAGE_KEY, "light");
    new Function(themeScript)();
    expect(document.documentElement.dataset.theme).toBe("light");
  });
});
