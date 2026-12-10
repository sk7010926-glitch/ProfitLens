import "@testing-library/jest-dom";
import { configure } from "@testing-library/react";

// Accommodate cold React.lazy() dynamic route imports across parallel Vitest workers
configure({ asyncUtilTimeout: 4500 });

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}
