# Cutting a fast-run plan

A plan is a `/tasks` plan (`plan_id`, `goal`, `tasks`) whose tasks also name a
`verify` command. The dispatcher refuses anything `tasks.py`'s compiler
refuses: a cycle, an unknown dependency, or two tasks without a dependency
between them that own the same path.

## One task is one pull request

Each task gets its own worktree cut from the default branch once its
dependencies have merged. The repository gate runs on its head, and
`land-pr.py` merges it. So a task must:

- land on its own and leave the default branch green;
- carry its own tests;
- leave the tree clean, with every change committed and inside `owns`.

A change that must land atomically (a renamed function and all its callers) is
one task, however many files it touches.

## Fields

| Field | Write |
|---|---|
| `key` | Short and stable: letters, digits, `-`, `_`. |
| `title` | A Conventional Commit subject; it becomes the pull request's title. |
| `description` | The worker's whole brief: it sees this, the repository and its agent instructions, nothing else. Say what to change and where, the edge cases, and what not to touch. |
| `acceptance` | What is true when the task is done, in one or two lines. |
| `owns` | Literal paths relative to the repository root; a directory covers what is inside it. Include the task's tests, any file it regenerates, and any file that states a fact the task changes, such as a count of files that a docs check derives. |
| `depends_on` | Only real gates, such as needing another's merged code to build or test this task. Consuming an interface another task builds is not one: see [Pin the seam instead of chaining](#pin-the-seam-instead-of-chaining). |
| `verify` | A shell command that exits 0 only when this task is done: its own tests, a targeted check. It runs in the task's worktree after the `Env bootstrap:` line, with `.venv` and `node_modules` linked from the main checkout. The full gate runs anyway. |
| `kind` | `implement` (default), `fix`, `review`, `docs`, `verify`, `collect`, `inventory`, `classify`. |
| `runtime` | Leave it `any` unless the task needs one tool. |
| `effort` | Only to raise the effort `kind` gives. Never lower it to go faster. |
| `timeout_minutes` | One attempt's cap; default 60, at most 480. |

## Pin the seam instead of chaining

A task that consumes an interface another task or session is building does not
depend on it when the plan pins that interface: field names, shapes, units
(for example "offsets in UTF-16 code units") and a small set of fixtures. Both
sides build against the pinned shape and start at the same time. Put it in the
`description` of every task on either side, since each worker sees only its own.

- Checking the two sides together is its own small task, or a step after both,
  and it depends on both.
- Keep `depends_on` for real gates: the task cannot be built or tested without
  the other's merged code, it needs a credential or an irreversible step done
  first, or it retires something the other task is replacing.
- If the pinned interface has to change, the task that owns it changes it and
  tells the consumers in the same step.
- When most tasks sit behind one task, check each dependency against this list.

## Width

The run is as wide as its widest dependency level, capped by the slots and by
memory. Width comes from independent file sets, so:

- Give every independent piece its own task.
- Files many tasks would touch — a changelog, an index or registry, a
  lockfile, a generated file — belong to one task, usually a last one that
  depends on the others. Shared files are where parallel work collides.
- A task smaller than its own review and gate costs more than it saves: merge
  pieces that only make sense together.
- A chain of dependencies runs one task at a time. If the plan is mostly a
  chain, check each link against
  [Pin the seam instead of chaining](#pin-the-seam-instead-of-chaining).

## Example

Three endpoints change at once; the shared docs and changelog land last, in
one task that waits for all three.

```json
{
  "plan_id": "api-422-20261128-2130",
  "goal": "Reject malformed input on /users, /orders and /invoices, and document it",
  "tasks": [
    {"key": "users", "title": "fix(api): reject malformed input on /users",
     "description": "In src/api/users.py, check the POST body with the existing src/api/validate.py helpers (do not change that file): email needs one @, name 1-100 characters. Return 422 naming the failing field. Cover each rule and one valid body in tests/api/test_users.py.",
     "acceptance": "A malformed /users body gets 422 naming the field; a valid one still gets 201",
     "owns": ["src/api/users.py", "tests/api/test_users.py"],
     "verify": "python3 -m pytest -q tests/api/test_users.py"},
    {"key": "orders", "title": "fix(api): reject malformed input on /orders",
     "description": "In src/api/orders.py, check the POST body with the existing src/api/validate.py helpers (do not change that file): quantity a positive integer, sku non-empty. Return 422 naming the failing field. Cover each rule and one valid body in tests/api/test_orders.py.",
     "acceptance": "A malformed /orders body gets 422 naming the field; a valid one still gets 201",
     "owns": ["src/api/orders.py", "tests/api/test_orders.py"],
     "verify": "python3 -m pytest -q tests/api/test_orders.py"},
    {"key": "invoices", "title": "fix(api): reject malformed input on /invoices",
     "description": "In src/api/invoices.py, check the POST body with the existing src/api/validate.py helpers (do not change that file): amount a positive number, currency a three-letter code. Return 422 naming the failing field. Cover each rule and one valid body in tests/api/test_invoices.py.",
     "acceptance": "A malformed /invoices body gets 422 naming the field; a valid one still gets 201",
     "owns": ["src/api/invoices.py", "tests/api/test_invoices.py"],
     "verify": "python3 -m pytest -q tests/api/test_invoices.py"},
    {"key": "docs", "title": "docs(api): document the 422 responses",
     "description": "In docs/api.md, add the 422 response and the field it names to /users, /orders and /invoices. Add one line under Unreleased in CHANGELOG.md.",
     "acceptance": "docs/api.md shows a 422 response for each of the three endpoints",
     "depends_on": ["users", "orders", "invoices"], "owns": ["docs/api.md", "CHANGELOG.md"],
     "kind": "docs", "verify": "test \"$(grep -c '422' docs/api.md)\" -ge 3"}
  ]
}
```
