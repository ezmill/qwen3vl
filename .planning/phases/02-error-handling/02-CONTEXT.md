# Phase 2: Error Handling - Context

**Gathered:** 2026-01-12
**Status:** Ready for planning

<vision>
## How This Should Work

When running overnight batch processing on 33K+ images, failures are inevitable — bad files, API timeouts, unexpected data. The system should silently skip any failures and keep processing, logging everything for morning review.

No interruption. No prompts. No crashes. Just keep going and log what happened.

In the morning, check the logs to see a quick count of failures at the top, then full details for each one — image name, what went wrong, traceback. Enough context to actually diagnose and fix issues.

</vision>

<essential>
## What Must Be Nailed

- **Never crash the batch** — A single bad image should NEVER take down a 33K image run. This is the non-negotiable.
- **Useful logging** — When something fails, capture enough detail to actually fix it next morning

</essential>

<boundaries>
## What's Out of Scope

- No specific exclusions — open to whatever makes sense for resilient batch processing

</boundaries>

<specifics>
## Specific Ideas

- Silent skip-and-log approach (not summary-at-end, not interactive)
- Quick failure count visible at top of logs
- Full details per failure: image name, error type, traceback

</specifics>

<notes>
## Additional Context

This phase builds on Phase 1 logging infrastructure. The logging module and CLI options are already in place — now using them for comprehensive error capture.

Priority is resilience over diagnostics. Better to skip and log than try to be clever with retries or categorization.

</notes>

---

*Phase: 02-error-handling*
*Context gathered: 2026-01-12*
