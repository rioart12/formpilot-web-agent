"""
State Stabilization Protocol
Ensures dynamic form rendering, debounced events, and pending asynchronous operations
reach a stable state before snapshotting.
Section 18: Stable(O_t) <=> d(O_t, O_{t-delta}) == 0 for K consecutive checks and !is_busy.
"""

import asyncio
import time
from playwright.async_api import Page

from asd_agent.state.models import FormObservation
from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.state.state_delta import StateDeltaEngine


IS_PAGE_BUSY_JS = """
() => {
  // Check aria-busy attributes or active loading indicators/spinners
  const busyEls = document.querySelectorAll('[aria-busy="true"], .spinner, [role="progressbar"], .loading');
  for (const el of busyEls) {
    const style = window.getComputedStyle(el);
    if (style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0') {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        return true;
      }
    }
  }
  return false;
}
"""


class StateStabilizer:
    """Awaits dynamic page stability across consecutive observation windows."""

    def __init__(
        self,
        poll_interval_ms: int = 75,
        consecutive_stable_checks: int = 4,
        max_timeout_ms: int = 2500,
    ):
        self.poll_interval = poll_interval_ms / 1000.0
        self.required_stable_checks = consecutive_stable_checks
        self.max_timeout = max_timeout_ms / 1000.0

    async def wait_for_stabilization(self, page: Page) -> FormObservation:
        start_time = time.time()
        prev_obs = await StateExtractor.extract_observation(page)
        stable_count = 0

        while (time.time() - start_time) < self.max_timeout:
            await asyncio.sleep(self.poll_interval)
            
            # 1. Check if browser has pending asynchronous/busy indicators
            is_busy = await page.evaluate(IS_PAGE_BUSY_JS)
            if is_busy:
                stable_count = 0
                prev_obs = await StateExtractor.extract_observation(page)
                continue

            curr_obs = await StateExtractor.extract_observation(page)
            delta = StateDeltaEngine.compute_delta(prev_obs, curr_obs)
            
            if not delta.has_semantic_changes():
                stable_count += 1
                if stable_count >= self.required_stable_checks:
                    return curr_obs
            else:
                # State mutated; reset stable counter
                stable_count = 0

            prev_obs = curr_obs

        # Fallback to current observation if timeout reached
        return prev_obs
