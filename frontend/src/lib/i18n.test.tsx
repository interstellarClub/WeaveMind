// @vitest-environment jsdom

import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { I18nProvider, LanguageToggle, useI18n } from "./i18n";

function Probe() {
  const { t } = useI18n();
  return <span>{t("任务中心")}</span>;
}

describe("I18nProvider", () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.localStorage.setItem("weavemind-language", "zh");
    document.documentElement.lang = "zh-CN";
  });

  it("switches between Chinese and English and persists the choice", () => {
    render(
      <I18nProvider>
        <Probe />
        <LanguageToggle />
      </I18nProvider>,
    );

    expect(screen.getByText("任务中心")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "语言" }));
    expect(screen.getByText("Tasks")).toBeTruthy();
    expect(window.localStorage.getItem("weavemind-language")).toBe("en");
    expect(document.documentElement.lang).toBe("en");
  });
});
