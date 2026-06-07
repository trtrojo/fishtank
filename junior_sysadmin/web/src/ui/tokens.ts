import type { Theme } from "../api/types";

export const MONO = "'IBM Plex Mono', monospace";
export const SANS = "'IBM Plex Sans', system-ui, sans-serif";

export function tokens(theme: Theme) {
  if (theme === "light") return {
    app: "oklch(0.965 0.004 255)", panel: "oklch(0.998 0.001 255)", raised: "oklch(0.975 0.003 255)",
    rail: "oklch(0.985 0.003 255)", line: "oklch(0.885 0.006 255)", lineSoft: "oklch(0.93 0.005 255)",
    txt: "oklch(0.27 0.015 255)", txt2: "oklch(0.46 0.012 255)", txt3: "oklch(0.62 0.012 255)",
    accent: "oklch(0.55 0.17 255)", accentText: "#fff", accentSoft: "oklch(0.55 0.17 255 / .12)",
    green: "oklch(0.55 0.14 150)", amber: "oklch(0.62 0.13 72)", red: "oklch(0.56 0.19 25)",
    greenSoft: "oklch(0.55 0.14 150 / .12)", amberSoft: "oklch(0.62 0.13 72 / .14)", redSoft: "oklch(0.56 0.19 25 / .1)",
    shadow: "0 1px 2px rgba(20,28,45,.06), 0 4px 14px rgba(20,28,45,.05)", dark: false,
  };
  return {
    app: "oklch(0.168 0.012 255)", panel: "oklch(0.205 0.014 255)", raised: "oklch(0.247 0.015 255)",
    rail: "oklch(0.185 0.013 255)", line: "oklch(0.31 0.015 255)", lineSoft: "oklch(0.26 0.013 255)",
    txt: "oklch(0.96 0.006 255)", txt2: "oklch(0.72 0.013 255)", txt3: "oklch(0.55 0.013 255)",
    accent: "oklch(0.64 0.16 255)", accentText: "#fff", accentSoft: "oklch(0.64 0.16 255 / .16)",
    green: "oklch(0.76 0.15 150)", amber: "oklch(0.80 0.14 75)", red: "oklch(0.66 0.19 25)",
    greenSoft: "oklch(0.76 0.15 150 / .15)", amberSoft: "oklch(0.80 0.14 75 / .16)", redSoft: "oklch(0.66 0.19 25 / .16)",
    shadow: "0 1px 2px rgba(0,0,0,.3), 0 8px 24px rgba(0,0,0,.22)", dark: true,
  };
}

export type Tokens = ReturnType<typeof tokens>;
