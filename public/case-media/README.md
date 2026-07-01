# Case detail screenshots

Drop screenshots here to replace the auto-generated visuals on each case-detail
page. Files are served at `/case-media/<file>` by Vite.

Naming convention (by use-case index, 0-based):

| File                  | Shows on the detail page                                  | Falls back to (if file absent) |
| --------------------- | --------------------------------------------------------- | ------------------------------ |
| `case-0-graph.png`    | under stage ② **Knowledge graph** — the node/connection view | generated KG snapshot + profile card |
| `case-0-feed.png`     | under stage ③ **Agent profiles** — the agent activity feed | generated 3-post feed |
| `case-1-graph.png`    | …same, for use-case index 1                               | … |
| `case-1-feed.png`     | …                                                         | … |
| …                     | (continue per case index)                                 | |

- Any image format works as long as the extension is `.png`.
- If a file is missing, the page silently shows the generated version instead —
  nothing breaks.
- Recommended width ~1400px (the column renders at 820px, so 2× is crisp).
