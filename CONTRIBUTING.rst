.. highlight:: shell

============
Contributing
============

`fhirpath`_ specification is really big job to be done completely, quite impossible to done for single person effort. This library currently
is in very early stage! but have solid starting point. Contributions are needed and welcome, and they are greatly appreciated! Every little bit
helps, and credit will always be given.

You can contribute in many ways:

Types of Contributions
----------------------

Report Bugs
~~~~~~~~~~~

Report bugs at https://github.com/nazrulworld/fhirpath/issues.

If you are reporting a bug, please include:

* Your operating system name and version.
* Any details about your local setup that might be helpful in troubleshooting.
* Detailed steps to reproduce the bug.

Fix Bugs
~~~~~~~~

Look through the GitHub issues for bugs. Anything tagged with "bug" and "help
wanted" is open to whoever wants to implement it.

Implement Features
~~~~~~~~~~~~~~~~~~

Look through the GitHub issues for features. Anything tagged with "enhancement"
and "help wanted" is open to whoever wants to implement it.

Write Documentation
~~~~~~~~~~~~~~~~~~~

fhirpath could always use more documentation, whether as part of the
official fhirpath docs, in docstrings, or even on the web in blog posts,
articles, and such.

Submit Feedback
~~~~~~~~~~~~~~~

The best way to send feedback is to file an issue at https://github.com/nazrulworld/fhirpath/issues.

If you are proposing a feature:

* Explain in detail how it would work.
* Keep the scope as narrow as possible, to make it easier to implement.
* Remember that this is a volunteer-driven project, and that contributions
  are welcome :)

Get Started!
------------

Ready to contribute? Here's how to set up `fhirpath` for local development.

1. Fork the `fhirpath` repo on GitHub.
2. Clone your fork locally::

    $ git clone git@github.com:your_name_here/fhirpath.git

3. Install your local copy into a virtualenv. Assuming you have virtualenvwrapper installed, this is how you set up your fork for local development::

    $ cd fhirpath/
    $ pipenv install --dev --pre -e .[test]
    $ pipenv shell
    $ buildout -c buildout.cfg

4. Create a branch for local development::

    $ git checkout -b name-of-your-bugfix-or-feature

   Now you can make your changes locally.

5. When you're done making changes, run the same checks CI runs (see
   `Continuous integration`_ below)::

    $ pip install -e ".[test,lint,docs,release]"
    $ black --check src/fhirpath tests scripts
    $ isort --check-only src/fhirpath tests scripts
    $ flake8 src/fhirpath tests scripts
    $ mypy src/fhirpath scripts
    $ pytest tests
    $ python scripts/release_tools.py check-matrix
    $ sphinx-build -W --keep-going -b html docs docs/_build/html

   The search tests start Elasticsearch and PostgreSQL in Docker, so Docker must be
   running.

6. Commit your changes and push your branch to GitHub::

    $ git add .
    $ git commit -m "Your detailed description of your changes."
    $ git push origin name-of-your-bugfix-or-feature

7. Submit a pull request through the GitHub website.

Pull Request Guidelines
-----------------------

Before you submit a pull request, check that it meets these guidelines:

1. The pull request should include tests.
2. If the pull request adds functionality, the docs should be updated. Put
   your new functionality into a function with a docstring, and add the
   feature to the list in README.rst.
3. The pull request must pass the ``ci-success`` check, which covers every
   supported Python version (currently 3.14 and 3.15).
4. User-visible changes get an entry under the unreleased version in HISTORY.rst.
5. If test coverage goes down, say why in the pull request description.

Tips
----

To run a subset of tests::

$ pytest tests/core

Continuous integration
----------------------

Two CI services check every pull request and every push to ``main``:

**GitHub Actions** (``.github/workflows/ci.yml``) runs everything and is the
gate. Its ``ci-success`` job is the only required status check on ``main``; it
passes when all of these pass:

* ``lint-changed``: black, isort, flake8 and mypy on the Python files the pull
  request changes. Always blocking.
* ``lint-all``: the same tools on the whole code base. It is reported but does
  not block until the existing lint and type debt is cleaned up. From release
  1.1.0 it must block: set the repository variable ``LINT_ALL_BLOCKING`` to
  ``true`` (the release workflow refuses to publish 1.1.0 or later otherwise).
* ``matrix-check``: the tested Python versions, the classifiers,
  ``requires-python``, ``mypy.ini`` and black's ``target_version`` agree.
* ``test (3.14)``, ``test (3.15)``: the full test suite including the search
  tests. ``test (3.16)`` runs on the upcoming Python pre-release and never blocks.
* ``docs``: the documentation builds without warnings.
* ``build``: the sdist and wheel build and pass ``twine check``.

Coverage from the 3.14 job on ``main`` goes to Codecov, which reports coverage
changes on pull requests (informational, configured in ``codecov.yml``).

**Travis CI** (``.travis.yml``) runs only the test suite on 3.14 and 3.15 (and
the 3.16 pre-release as an allowed failure) as an independent second opinion.
A Travis failure or outage never blocks a merge or a release.

A newer push to a pull request cancels the older run on both services. To add
or drop a Python version, change the classifiers, ``requires-python``,
``mypy.ini``, black's ``target_version``, the ``test`` matrix in ``ci.yml`` and
``.travis.yml`` together; ``matrix-check`` fails until they agree.

Documentation is published to GitHub Pages
(https://nazrulworld.github.io/fhirpath/) by ``.github/workflows/docs.yml`` on
every push to ``main``. If the build fails, the published site stays as it was.

Releasing
---------

Releases are published by ``.github/workflows/release.yml``, never from a
laptop. Nobody needs PyPI credentials: PyPI and Test PyPI trust the workflow
itself (trusted publishing).

1. **Prepare** in a pull request: set the new version in ``pyproject.toml`` and
   give its HISTORY.rst section a date, for example ``1.2.0 (2027-01-15)``.
   ``fullrelease``/``prerelease`` from zest.releaser can do this; it is set up
   to create ``v``-prefixed tags and never to upload. Merge the pull request.
2. **Tag** the merge commit on ``main`` and push the tag::

    $ git switch main && git pull
    $ git tag v1.2.0
    $ git push origin v1.2.0

   For a pre-release use, for example, ``v1.2.0rc1`` (the version in
   ``pyproject.toml`` must be ``1.2.0rc1``; its notes may come from the
   ``1.2.0 (unreleased)`` section).
3. **The workflow** runs the full CI on the tagged commit and refuses to
   continue if the tag does not match the version, the commit is not on
   ``main``, the version is already on PyPI or Test PyPI, HISTORY.rst has no
   notes for it, or a runtime dependency has a known vulnerability. It then
   builds the packages once and uploads them to Test PyPI, installs that
   upload, imports it and checks ``fhirpath --version``.
4. **Check and approve.** The run waits at ``publish-pypi``. Look at the
   package on https://test.pypi.org/project/fhirpath/ (optionally
   ``pip download --no-deps -i https://test.pypi.org/simple/ fhirpath==1.2.0``),
   then open the run in the Actions tab and choose *Review deployments* ->
   *pypi* -> *Approve and deploy*. Approvers are the repository maintainers;
   the person who pushed the tag may approve. A pending approval expires after
   30 days.
5. **Publish.** The same files go to PyPI, the workflow checks that the PyPI
   files match the build byte for byte, and creates the GitHub release with
   the HISTORY.rst notes and the files attached.

If something goes wrong:

* **Rejected or expired approval, failed smoke test:** nothing reached PyPI.
  Fix the problem, bump the version (Test PyPI never accepts the same version
  twice, e.g. ``1.2.0rc2``) and tag again.
* **PyPI upload failed part-way:** re-run the failed ``publish-pypi`` job from
  the run page; it uploads only the missing files.

One-time setup (maintainers)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

These live in GitHub, PyPI and Travis settings, not in the repository:

* GitHub -> Settings -> Environments: ``testpypi`` and ``pypi`` (both limited
  to tags ``v*``); ``pypi`` with *Required reviewers* = maintainers and
  *Prevent self-review* off.
* GitHub -> Settings -> Pages: *Source* = GitHub Actions.
* GitHub -> Settings -> Rules: ``main`` requires a pull request and the
  ``ci-success`` check; tags ``v*`` can only be created or deleted by
  maintainers.
* GitHub -> Settings -> Secrets and variables -> Actions: variable
  ``LINT_ALL_BLOCKING=false``; secret ``CODECOV_TOKEN``.
* PyPI and Test PyPI -> project ``fhirpath`` -> Publishing: add a GitHub
  trusted publisher with owner ``nazrulworld``, repository ``fhirpath``,
  workflow ``release.yml`` and environment ``pypi`` (on pypi.org) or
  ``testpypi`` (on test.pypi.org).
* Travis CI -> repository settings: enable *Auto cancel pull request builds*.

.. _`fhirpath`: http://hl7.org/fhirpath/
