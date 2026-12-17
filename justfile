set dotenv-load

# Just is a command runner. It can be used to provide a shorthand to run
# complex commands, for example `just lint` for `python -m kensho_lint.lint...`

# Here are some installation instructions:
# https://github.com/casey/just?tab=readme-ov-file#installation
# Once installed, you can run any of the commands in this file by
# prepending them with `just`, for example `just lint` to run the linter.
# Run `just` shows a list of all available commands

# If there are commands that you believe can be useful to other contributors,
# feel free to add them.


default:
    just --list

alias l := lint
# Lint the app directory (both lint and l work). For verbose, use `just lint --verbose`
lint *args:
    python -m mypy --config-file pyproject.toml kfinance {{args}}
    # The ruff linters (check) and formatters (format) are separate.
    # See https://docs.astral.sh/ruff/formatter/#sorting-imports
    python -m ruff --config pyproject.toml check kfinance --fix {{args}}
    python -m ruff --config pyproject.toml format kfinance {{args}}
    nbqa mypy example_notebooks

alias t := unit-test
# Run unit tests. Use args for optional settings
unit-test *args:
    python -m pytest {{args}}

# Build the sphinx documents locally
# First, copy the dependencies in docs/requirements.txt into pyproject.toml and install in a venv.
# Don't merge changes to pyproject and docs/output into the remote repo!
sphinx *args:
    PYTHONPATH="${PYTHONPATH:-}:." sphinx-build docs docs/output

# Install all dependencies including dev dependencies
install-deps:
    pip install -e .[dev]

# Sync all dependencies (including dev) through the Kensho PyPI mirror, for machines
# where the VPN blocks public PyPI. uv.lock is always left pointing at public PyPI,
# so it stays safe to commit. Extra args go to `uv sync`, e.g. `just uv-sync-kensho --frozen`.
uv-sync-kensho *args:
    #!/usr/bin/env bash
    set -euo pipefail

    # Package hashes are identical on the mirror and on PyPI; only the URLs differ.
    to_mirror() {
        sed -e 's#https://pypi\.org/simple#https://pypi.infra.kensho.com/simple#g' \
            -e 's#https://files\.pythonhosted\.org/packages/#https://pypi.infra.kensho.com/packages/packages/#g' \
            uv.lock > uv.lock.tmp && mv uv.lock.tmp uv.lock
    }
    to_public() {
        sed -e 's#https://pypi\.infra\.kensho\.com/simple#https://pypi.org/simple#g' \
            -e 's#https://pypi\.infra\.kensho\.com/packages/packages/#https://files.pythonhosted.org/packages/#g' \
            uv.lock > uv.lock.tmp && mv uv.lock.tmp uv.lock
    }

    # However this script exits (success, failure or Ctrl-C), put uv.lock back to public PyPI.
    finish() {
        status=$?
        rm -f uv.lock.tmp
        if [ -f uv.lock ]; then
            to_public
            if grep -q 'pypi\.infra\.kensho\.com' uv.lock; then
                echo "error: uv.lock still references the Kensho mirror; do not commit it" >&2
                exit 1
            fi
        fi
        exit "$status"
    }
    trap finish EXIT

    # Point the lock at the mirror first, so uv sees it as consistent with the index
    # it's using and keeps the locked versions instead of re-resolving everything.
    if [ -f uv.lock ]; then
        to_mirror
    fi

    UV_DEFAULT_INDEX=https://pypi.infra.kensho.com/simple \
        uv sync --system-certs --extra dev {{args}}

# Test the Read the Docs build locally before committing. It builds your current changes
# (committed, uncommitted and untracked) in a throwaway clone in a temp folder, following the
# same steps as the real Read the Docs job. It never pushes, never contacts Read the Docs and
# never modifies this checkout. Packages come from public PyPI, like the real job; behind
# the VPN, run `PIP_INDEX_URL=https://pypi.infra.kensho.com/simple just test-readthedocs`.
# Keep the steps below in sync with .readthedocs.yaml.
test-readthedocs:
    #!/usr/bin/env bash
    set -euo pipefail
    repo="{{justfile_directory()}}"
    work="${TMPDIR:-/tmp}"
    work="${work%/}/kfinance-test-readthedocs"
    export PIP_DISABLE_PIP_VERSION_CHECK=1 READTHEDOCS=True READTHEDOCS_OUTPUT="$work/output"
    step() { echo; echo "\$ $*"; "$@"; }

    # The Python version Read the Docs uses (build.tools.python in .readthedocs.yaml).
    py_version=$(sed -nE 's/^[[:space:]]+python:[[:space:]]*"?([0-9]+\.[0-9]+)"?[[:space:]]*$/\1/p' \
        "$repo/.readthedocs.yaml" | head -1)
    if [ -z "$py_version" ]; then
        echo "error: could not read build.tools.python from .readthedocs.yaml" >&2
        exit 1
    fi
    if ! python_bin=$(uv python find --system "$py_version" 2>/dev/null); then
        echo "Installing Python $py_version with uv (set UV_SYSTEM_CERTS=1 if behind Zscaler)..."
        uv python install "$py_version"
        python_bin=$(uv python find --system "$py_version")
    fi

    # Throwaway clone of HEAD plus every local change. The clone has no remote, so nothing
    # done in it can be pushed anywhere.
    rm -rf "$work"
    mkdir -p "$work"
    git clone --quiet "$repo" "$work/repo"
    git -C "$work/repo" remote remove origin
    git -C "$repo" diff HEAD --binary > "$work/changes.patch"
    if [ -s "$work/changes.patch" ]; then
        git -C "$work/repo" apply "$work/changes.patch"
    fi
    (cd "$repo" && git ls-files -z --others --exclude-standard) > "$work/untracked.list"
    if [ -s "$work/untracked.list" ]; then
        (cd "$repo" && tar --null -T "$work/untracked.list" -cf -) | tar -xf - -C "$work/repo"
    fi
    echo "Building $(git -C "$repo" rev-parse --short HEAD) plus local changes with Python $py_version in $work"

    # The same sequence as the real Read the Docs job.
    step "$python_bin" -m venv "$work/venv"
    source "$work/venv/bin/activate"
    cd "$work/repo"
    # build.jobs.pre_install
    step git update-index --assume-unchanged docs/conf.py
    # Read the Docs' own install steps, then python.install
    step python -m pip install --quiet --upgrade --no-cache-dir pip setuptools
    step python -m pip install --quiet --upgrade --no-cache-dir sphinx
    step python -m pip install --quiet --upgrade --upgrade-strategy only-if-needed --no-cache-dir .
    step python -m pip install --quiet --exists-action=w --no-cache-dir -r docs/requirements.txt
    # build.jobs.pre_build
    step pip install --quiet langchain-core
    step python docs/build_tool_calling_documentation.py
    # The Sphinx build itself (sphinx.configuration: docs/conf.py)
    cd docs
    step python -m sphinx -T -b html -d _build/doctrees -D language=en . "$READTHEDOCS_OUTPUT/html"

    echo
    echo "Read the Docs build succeeded. Open $READTHEDOCS_OUTPUT/html/index.html to review it."
