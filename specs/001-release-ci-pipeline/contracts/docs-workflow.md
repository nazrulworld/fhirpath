# Contract: Documentation workflow — `.github/workflows/docs.yml`

**Triggers**: `push` to `main`; `workflow_dispatch` (manual re-publish).

**Workflow permissions**: `contents: read`. **Concurrency**: group `pages`,
`cancel-in-progress: false` (a running deploy finishes; the newest queued run wins).

| Job | Needs | Environment | Extra permissions | Does |
|---|---|---|---|---|
| `build` | — | — | — | Python 3.14; `pip install -e .[docs]`; `sphinx-build -W --keep-going -b html docs docs/_build/html`; `actions/upload-pages-artifact` |
| `deploy` | `build` | `github-pages` (URL output = site URL) | `pages: write`, `id-token: write` | `actions/deploy-pages` |

**Guarantees**

- A failing `build` means `deploy` does not run; the previous deployment stays live (FR-018).
- Only `main` content is published; one version of the docs (clarification Q2).
- The same `sphinx-build` command runs as the `docs` check in `ci.yml`, so a PR that would
  break publishing fails before merge (FR-017).

**Repository settings**: Pages → Source: *GitHub Actions*. Site URL
`https://nazrulworld.github.io/fhirpath/` (or `https://nazrul.me/fhirpath/` via the user-site
custom domain).
