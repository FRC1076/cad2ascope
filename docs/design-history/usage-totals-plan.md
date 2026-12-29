# Plan: count how the web page gets used

> **Historical record.** First written on 2026-12-28, while cad2ascope was being built. It may not match how cad2ascope works now. For current documentation, see [docs/README.md](../README.md).

Status: built on 2026-12-28, waiting for Bill's review.

## Why

We can't see where people get stuck, or which problems stop their builds. Totals show what to fix first. Bill's rule: anything that is counted must be disclosed.

## What it does

On ascope.cad2tools.org, `web/static/count.js` sends fixed words such as `build:finished` to a counter, which adds 1 to a total for the day. [The privacy page](https://cad2tools.org/privacy) lists all of them. The footer says that the page counts, and has a switch to turn it off.

## Choices

- **Totals only.** The counter has no row for a person, a visit or a message. The words from one build are added to separate totals, so they can't be put back together.
- **Known problems, not messages.** An error message can hold part and file names. The page matches it against a list and sends only the word for that problem.
- **Never in `cad2ascope app`.** `scripts/build-web.py` adds `count.js` to the web page only. The page also checks its own address, so the copy on GitHub Pages and a copy on your computer send nothing.
- **The switch also stops Cloudflare's visit counter.** The page loads that script itself, and only when counting is on.
- **Global Privacy Control and Do Not Track** turn counting off without asking.
- **Counting can't break the page.** `tests/test_count.py` checks that a counter that fails, or is blocked, changes nothing.

## When you change the page

- To count something new, first add it to the privacy page. Then add it to the counter's list, which refuses everything else.
- When you change an error message, `tests/test_count.py` may ask you to update `PROBLEMS` in `count.js`.
- Cloudflare's report names the slowest part of the page by its `id` and `class`. Never put a name from someone's CAD in one.
