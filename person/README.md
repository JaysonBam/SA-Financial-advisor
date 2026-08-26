# One person's authoritative financial state

- `profile.yml` records the person, household context, values, constraints, and protected spending.
- `goals.yml` records approved goals separately so goals can change without replacing the profile.
- `active-plan.yml` is the only authoritative approved budget, contribution plan, and review triggers.
- `decision-history.yml` records explicit profile, goal, and plan decisions in order.
- `adviser-brief.yml` is a compact, rebuildable context entry point; it is not a second source of truth.

Files contain JSON-formatted YAML so they remain readable and require no extra Python package. Financial state is ignored by Git. A conversation may discuss alternatives freely; only an explicitly approved change updates authoritative state.
