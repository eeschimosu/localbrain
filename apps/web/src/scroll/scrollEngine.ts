import Lenis from "lenis";
import { pinProgress } from "./scrollMath.ts";

type FrameCallback = (time: number) => void;

const subscribers = new Set<FrameCallback>();
let lenis: Lenis | null = null;

export function startScroll(): () => void {
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!reduced) {
    lenis = new Lenis({ lerp: 0.09, smoothWheel: true, wheelMultiplier: 0.9 });
  }

  let raf = 0;
  const loop = (time: number) => {
    lenis?.raf(time);
    subscribers.forEach((fn) => fn(time));
    raf = requestAnimationFrame(loop);
  };
  raf = requestAnimationFrame(loop);

  return () => {
    cancelAnimationFrame(raf);
    lenis?.destroy();
    lenis = null;
  };
}

export function onFrame(fn: FrameCallback): () => void {
  subscribers.add(fn);
  return () => {
    subscribers.delete(fn);
  };
}

export function drive(
  section: HTMLElement,
  render: (p: number, rect: DOMRect, vh: number) => void,
): () => void {
  let last = -1;
  // Render initial state synchronously once so first paint matches scroll position
  const initial = pinProgress(section);
  last = initial.p;
  render(initial.p, initial.rect, initial.vh);

  return onFrame(() => {
    const { p, rect, vh } = pinProgress(section);
    if (Math.abs(p - last) < 0.00005) return;
    const offscreen = rect.bottom < -vh * 0.25 || rect.top > vh * 1.25;
    // If the user jumped completely past the section, still settle once to 0 or 1.
    if (offscreen && p > 0 && p < 1) return;
    last = p;
    render(p, rect, vh);
  });
}

export function scrollToTarget(hashOrY: string | number): void {
  const target =
    typeof hashOrY === "number" ? hashOrY : document.querySelector<HTMLElement>(hashOrY);
  if (target === null) return;
  if (lenis) {
    lenis.scrollTo(target, { duration: 1.4 });
  } else if (typeof target === "number") {
    window.scrollTo({ top: target });
  } else {
    target.scrollIntoView();
  }
}
