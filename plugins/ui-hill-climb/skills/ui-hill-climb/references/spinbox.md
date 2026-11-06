# Product direction — Spinbox

Load this when the target is Spinbox, and pass it to every reviewer as the direction constraints.

Spinbox is a technical platform for running isolated sandboxes, development environments and AI
agents. Its users are infrastructure engineers, platform engineers and security-conscious
developers. The interface should communicate precision, reliability, performance and operational
clarity.

- Favor information-dense, readable, well-structured views. Not every fact is a card.
- Bounded content width on large displays; tables, logs and other technical views may expand.
- A clear distinction between navigation, primary content, contextual detail, and operational
  actions (start, stop, destroy, snapshot). Destructive actions look destructive.
- Statuses, metrics, logs and identifiers keep a clear hierarchy. IDs, hashes, image names and
  timestamps in a monospace face, copyable, never truncated without a way to see them whole.
- Restrained color with semantic meaning: one color per state (running, starting, stopped, failed),
  the same everywhere.
- Technical data is easy to scan and compare: aligned numbers, units, sortable columns.
- Empty, loading, warning and error states are designed, not afterthoughts.
- Coherent with the existing Spinbox brand. Not a generic SaaS dashboard.

References are developer and infrastructure consoles (cloud provider consoles, CI and deployment
dashboards, observability tools), never landing pages. Reviewers score `identity` on whether the UI
feels purpose-built for a serious infrastructure product.
