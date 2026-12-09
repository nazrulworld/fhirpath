# Feature Specification: Release and CI Pipeline

**Feature Branch**: `001-release-ci-pipeline`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "release and CI. This project would be released to Pypi using github workflow, first upload to test pypi after then on manually aprroval upload to production pypi. Documents would be hosted to github page using workflow. This project would use github CI along side with travis CI"

## Clarifications

### Session 2026-12-09

- Q: Which Python versions should CI test on every pull request? → A: 3.14 and 3.15 blocking, plus 3.16 pre-release as non-blocking; minimum supported version is 3.14.
- Q: When should lint, formatting and type-checking failures start blocking merges? → A: Immediately for files changed in the pull request; the whole code base must pass by the next minor release, after which the checks block for all files.
- Q: Can the person who pushed the release tag also approve the upload to production PyPI? → A: Yes; any maintainer, including the one who pushed the tag, can approve.
- Q: Which version tag format should start a release? → A: `v` prefix, e.g. `v1.2.0` (pre-releases e.g. `v1.2.0rc1`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every change is verified automatically (Priority: P1)

A contributor opens a pull request (or a maintainer pushes to the main branch). Without anyone doing anything by hand, the project's checks run: the test suite on every supported Python version, the search tests that need their backing services, and the static checks (lint, import order, formatting, typing). The result of each check shows on the pull request, and a maintainer can see at a glance whether the change is safe to merge. Checks run on two independent CI services, GitHub's built-in CI and Travis CI, so the project is not dependent on a single provider.

**Why this priority**: Nothing can be released safely without trustworthy verification. It is also the base the release pipeline depends on: a release is only allowed from a commit that passed CI.

**Independent Test**: Open a pull request with one passing change and one with a deliberately failing test. The first shows all checks green on both CI services; the second shows a failing check that names the failing test.

**Acceptance Scenarios**:

1. **Given** a pull request against the main branch, **When** it is opened or updated, **Then** the checks run on both CI services and report a pass/fail status on the pull request.
2. **Given** a change that breaks a test on only one supported Python version, **When** CI runs, **Then** the check for that version fails and the others pass, so the maintainer can see which version broke.
3. **Given** a change that only breaks formatting or typing rules, **When** CI runs, **Then** the static-check job reports the problem as its own result, separate from the test results.
4. **Given** a push to the main branch, **When** CI finishes, **Then** test coverage is reported to the project's coverage service.

---

### User Story 2 - Maintainer publishes a release with a staging step and an approval gate (Priority: P1)

A maintainer decides to release a new version. They mark the release (by pushing a version tag). The pipeline builds the distributable packages once, checks them, and uploads them to the Test PyPI staging index. The maintainer (or another approver) installs the package from Test PyPI to confirm it works. Only after a person with release rights explicitly approves does the pipeline upload the very same packages to the production PyPI index. No one needs to keep upload credentials on their own machine.

**Why this priority**: This is the core of the request. Releasing by hand from a laptop is error-prone (wrong files, stale builds, leaked credentials), and the staging step catches broken packages before users see them.

**Independent Test**: Push a pre-release tag. Confirm the package shows up on Test PyPI and can be installed from there, that production PyPI is unchanged while approval is pending, and that after approval the same version appears on production PyPI with files identical to those on Test PyPI.

**Acceptance Scenarios**:

1. **Given** a commit on the main branch that passed CI, **When** a maintainer pushes a version tag, **Then** the packages are built and uploaded to Test PyPI without further action.
2. **Given** the packages are on Test PyPI, **When** no approver has approved yet, **Then** nothing is uploaded to production PyPI and the release waits.
3. **Given** a release waiting for approval, **When** an authorised approver approves it, **Then** the identical files (same checksums) are uploaded to production PyPI.
4. **Given** a release waiting for approval, **When** the approver rejects it or the wait times out, **Then** production PyPI is never touched and the maintainer can fix the problem and release a new version.
5. **Given** a version tag that does not match the version declared in the package metadata, **When** the release starts, **Then** it stops before uploading anywhere and says why.
6. **Given** a version tag on a commit whose CI failed, **When** the release starts, **Then** it stops before uploading anywhere.

---

### User Story 3 - Documentation is published to GitHub Pages automatically (Priority: P2)

The project documentation (user guide and API reference) is built and published to the project's GitHub Pages site by a workflow, so readers always find documentation matching the code, without a maintainer building and uploading it by hand. Documentation builds are also checked on pull requests, so a change that breaks the docs build is caught before merge.

**Why this priority**: Up-to-date documentation matters to users, but the library can be released and used without it, so it comes after verification and publishing.

**Independent Test**: Merge a change that edits a documentation page and confirm the change appears on the GitHub Pages site within the stated time. Open a pull request that breaks the docs build and confirm a failing check appears.

**Acceptance Scenarios**:

1. **Given** a documentation change is merged, **When** it is merged to the main branch, **Then** the GitHub Pages site shows the updated content.
2. **Given** a pull request that breaks the documentation build (for example, a broken cross-reference or a malformed page), **When** CI runs, **Then** a docs check fails on the pull request and the live site is unchanged.
3. **Given** the documentation build fails after a merge, **When** the publishing workflow runs, **Then** the previously published site stays online unchanged.

---

### Edge Cases

- A version number that already exists on Test PyPI or production PyPI (indexes never allow re-uploading a version): the release stops with a clear message and does not overwrite anything.
- Upload to Test PyPI succeeds but upload to production PyPI fails part-way (for example, the wheel uploads but the source archive does not): the maintainer can re-run just the production step and it uploads only what is missing.
- A tag is pushed for a commit that is not on the main branch: the release is refused.
- A pre-release tag (alpha, beta, release candidate): it goes through the same staging and approval path and is marked as a pre-release on the indexes.
- Travis CI is unavailable or out of build credits: GitHub CI still gives a result, and the Travis status does not block a release on its own (see FR-004).
- The search tests' backing services fail to start in CI: the job fails with a message that points to the service, not to a misleading test failure.
- The Python versions in the CI matrix drift from the versions the package says it supports: CI detects this and fails.

## Requirements *(mandatory)*

### Functional Requirements

**Continuous integration**

"GitHub CI" means GitHub Actions; "production PyPI" means pypi.org and "Test PyPI" means test.pypi.org.


- **FR-001**: The project MUST run its full test suite automatically on every pull request and every push to the main branch, on every Python version the package declares support for: 3.14 and 3.15, whose failures block merge and release. The test suite MUST also run on the 3.16 pre-release, whose failures are reported but do not block.
- **FR-002**: The project MUST run static checks (lint, import order, formatting, type checking) automatically on every pull request and push to the main branch, reported as a separate result from the tests. Failures in files changed by the pull request MUST block merge from the start. Failures in unchanged files are reported but do not block until the next minor release; from that release on, the checks MUST pass for the whole code base and block for all files.
- **FR-003**: CI MUST run on both GitHub's built-in CI and Travis CI, with each service's result shown on the pull request. Responsibilities are divided as follows: GitHub CI runs everything (static checks, the full test matrix including the search tests, the documentation build, and a package build check); Travis CI runs only the full test matrix, as an independent second opinion on the tests.
- **FR-004**: The GitHub CI result MUST be the required gate for merging and for releases; a Travis CI outage MUST NOT by itself block a merge or a release.
- **FR-005**: CI MUST report test coverage to the project's coverage service on pushes to the main branch.
- **FR-006**: CI MUST cancel superseded runs for the same pull request when a newer commit is pushed.
- **FR-007**: The package metadata MUST declare a minimum of Python 3.14 (`requires-python`, classifiers, type-checker target all agreeing), and CI MUST verify that the set of blocking tested Python versions matches the stable versions declared in the package metadata.

**Release**

- **FR-008**: A release MUST be started by pushing a version tag of the form `v<version>` (for example `v1.2.0`, or `v1.2.0rc1` for a pre-release); tags in any other form MUST NOT start a release. No other action may publish to production PyPI.
- **FR-009**: The release MUST stop before any upload if the tag does not match the package's declared version, if the tagged commit is not on the main branch, or if CI did not pass for that commit.
- **FR-010**: The release MUST build the source archive and wheel exactly once, validate their metadata, and use these same files for both Test PyPI and production PyPI.
- **FR-011**: The release MUST upload to Test PyPI first, and MUST NOT upload to production PyPI until the Test PyPI upload succeeded.
- **FR-012**: The upload to production PyPI MUST require an explicit approval from a person on a configured list of approvers (the repository maintainers). The maintainer who pushed the tag MAY approve their own release. The approval MUST be recorded (who approved and when).
- **FR-013**: Publishing MUST NOT rely on long-lived upload passwords or tokens stored in the repository or on maintainers' machines; the indexes MUST trust the release workflow directly.
- **FR-014**: After a successful production upload, a GitHub release MUST be created for the tag, with the built files attached and the changelog entry for that version as the release notes.
- **FR-015**: The release MUST verify the package installs and imports from Test PyPI before the approval step is offered.

**Documentation**

- **FR-016**: Documentation (user guide and API reference) MUST be built by a workflow and published to the project's GitHub Pages site on every push to the main branch, with no manual upload step. Only one version of the docs (the current main branch) is hosted.
- **FR-017**: The documentation build MUST run as a check on pull requests, and MUST fail on any build warning (for example broken references or modules that cannot be imported).
- **FR-018**: A failed documentation build MUST NOT replace or remove the currently published site.

**Housekeeping**

- **FR-019**: Contributor documentation MUST describe how to cut a release, who can approve it, and how CI is organised across the two services.
- **FR-020**: Outdated release and docs-hosting paths that conflict with the new pipeline (for example, the manual upload target in the Makefile and the stale Read the Docs configuration) MUST be removed or updated so there is one documented way to release and one place docs are hosted.

### Key Entities

- **Version tag**: A git tag `v<version>` naming the version being released; it triggers the release and must match the package's declared version.
- **Release artifacts**: The source archive and wheel built once per release; the same files go to both indexes and are attached to the GitHub release.
- **Approval record**: Who approved the production upload, and when.
- **Approvers**: The people allowed to approve a production upload (the repository maintainers, including the release's tagger).
- **CI result**: The pass/fail status of each check (per Python version, static checks, docs build) on each CI service, for one commit.
- **Documentation site**: The published GitHub Pages site built from the docs source.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A maintainer can release a new version with exactly two manual actions: pushing a tag and approving the production upload.
- **SC-002**: 100% of production releases have first been installed from the staging index and approved by a named approver.
- **SC-003**: 0 credentials for the package indexes are stored in the repository or on maintainers' machines.
- **SC-004**: Files on production PyPI are byte-identical to those on Test PyPI for every release.
- **SC-005**: A contributor gets a pass/fail result for a pull request within 30 minutes of pushing.
- **SC-006**: A merged documentation change is visible on the public docs site within 15 minutes of the merge.
- **SC-007**: Every Python version the package declares support for is tested on every pull request.
- **SC-008**: A new maintainer can cut their first release by following the contributor docs alone, without asking for help.

## Assumptions

- The repository is hosted at github.com/nazrulworld/fhirpath, and the maintainer has admin rights there and owner rights for the `fhirpath` project on both Test PyPI and production PyPI (needed to register the release workflow as a trusted publisher).
- Versions follow the existing scheme in the package metadata (currently 1.0.0); the tag is the version with a `v` prefix, and the tag check strips the `v` before comparing with the package version.
- The metadata is currently inconsistent (minimum 3.11, classifiers 3.14-3.16, Travis tests 3.10-3.14); this feature aligns it on 3.14 as the minimum, with 3.14 and 3.15 supported and 3.16 tracked as a pre-release.
- Search tests keep using container-based Elasticsearch and PostgreSQL services, which both CI services can provide.
- The existing coverage service (Codecov) stays; its token is configured in each CI service's settings.
- The changelog stays in HISTORY.rst and is the source for release notes.
- Approval is done through GitHub's built-in deployment approval for a protected environment; approvers are the repository maintainers. Self-approval is allowed because the project has a single active maintainer; requiring a second approver can be enabled later in the repository settings without changing the pipeline.
- Because docs follow the main branch, they may describe changes not yet released to PyPI; this is accepted.
- Out of scope: versioned documentation (separate "latest"/"stable" sites), publishing to conda or other indexes, signing releases beyond what the indexes provide, automatic version bumping, and nightly or scheduled builds.
