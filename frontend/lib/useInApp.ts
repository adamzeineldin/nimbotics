"use client";

import { useSyncExternalStore } from "react";
import { ENGINE_BASE } from "./api";
import { servedByEngine } from "./inApp";

const never = () => () => {};

/** True inside the Nimbotics app's window (D125). False while the page is prerendered, so the export stays the same. */
export function useInApp(): boolean {
  return useSyncExternalStore(never, () => servedByEngine(window.location.origin, ENGINE_BASE), () => false);
}
