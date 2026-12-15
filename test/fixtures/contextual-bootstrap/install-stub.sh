#!/bin/sh
# Exercise the real installer without a package install or network access.
set -eu
fixture_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$fixture_dir/../../.." && pwd)
stub_dir=$(mktemp -d)
trap 'rm -rf "$stub_dir"' EXIT HUP INT TERM
printf '#!/bin/sh\nexit 0\n' > "$stub_dir/npm"
printf '#!/bin/sh\necho 0.0.0-stub\n' > "$stub_dir/spyglass"
chmod +x "$stub_dir/npm" "$stub_dir/spyglass"
PATH="$stub_dir:$PATH" sh "$repo_root/public/install"
