#!/bin/bash
# Runs clippy and every test of BRANCH on Linux.
set -uo pipefail
branch=$1 shard=$2 with=${3:-main}
export CARGO_TERM_COLOR=never PATH="$HOME/.cargo/bin:$PATH"
date; nproc; free -g | sed -n 2p
rustup toolchain install stable --profile minimal -c clippy >/dev/null 2>&1; rustup default stable; rustc --version
cargo mutants --version >/dev/null 2>&1 || cargo install cargo-mutants@27.1.0 --locked -q
cargo nextest --version >/dev/null 2>&1 || cargo install cargo-nextest@0.9.154 --locked -q
# Some tests of nook-cli and of nook-platform-experiments use these.
{ command -v ssh-keygen && command -v sshd && command -v zsh; } >/dev/null || { apt-get update -qq; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq openssh-client openssh-server zsh; } >/tmp/apt.log 2>&1 || echo "WARNING: no ssh or zsh, see /tmp/apt.log"
echo "tools ready $(date)"
git fetch -q --unshallow origin 2>/dev/null; git fetch -q origin main "$branch"
git fetch -q origin main:refs/remotes/origin/main "$with:refs/remotes/origin/$with" "$branch:refs/remotes/origin/$branch"
rm -rf /tmp/r; git clone -q --no-checkout . /tmp/r; git -C /tmp/r fetch -q "$PWD" "refs/remotes/origin/*:refs/remotes/o/*"
# Some tests take a permission away, which means nothing to root.
id runner >/dev/null 2>&1 || useradd -m -s /bin/bash runner
for d in .cargo .rustup; do [ -d "$HOME/$d" ] && [ ! -e "/home/runner/$d" ] && cp -a "$HOME/$d" "/home/runner/$d"; done
[ -n "${CARGO_HOME:-}" ] && [ ! -e /home/runner/.cargo ] && cp -a "$CARGO_HOME" /home/runner/.cargo
[ -n "${RUSTUP_HOME:-}" ] && [ ! -e /home/runner/.rustup ] && cp -a "$RUSTUP_HOME" /home/runner/.rustup
chown -R runner:runner /home/runner /tmp/r
cat > /tmp/as-runner.sh <<'RUNNER'
set -uo pipefail
branch=$1 shard=$2 with=$3; unset CARGO_HOME RUSTUP_HOME
echo "as $(id -un), $(cargo mutants --version), $(cargo nextest --version | head -1)"
cd /tmp/r; git checkout -q --detach "o/$branch"; git log -1 --format='commit %h'
base=$(git merge-base --all "o/$with" HEAD); echo "base $base"; [ "$(wc -w <<<"$base")" = 1 ] || { echo "ERROR more than one base"; echo "== end"; exit 1; }
if [ "${shard%/*}" = 0 ]; then
echo "== clippy $(date)"
cargo clippy --workspace --all-targets --locked -- -D warnings 2>&1 | grep -E "^(error|warning)|-->" | head -40; echo "clippy ended with ${PIPESTATUS[0]}"
fi
echo "== tests $(date)"
cargo nextest run --workspace --locked --no-fail-fast --partition "slice:$((${shard%/*} + 1))/${shard#*/}" > /tmp/suite.log 2>&1; echo "tests ended with $?"
sed 's/\x1b\[[0-9;]*m//g' /tmp/suite.log | grep -E "Summary|^ +(FAIL|TIMEOUT|SIG[A-Z]+) \[|^error" | sort -u | head -60
echo "== output of what failed"
sed 's/\x1b\[[0-9;]*m//g' /tmp/suite.log | grep -A6 "panicked at" | head -120
echo "== end $(date)"
RUNNER
# The tests need a newer Git than that of Ubuntu 24.04. It needs no HTTPS here.
V=2.56.1
if [ ! -x /opt/git-$V/bin/git ]; then
  mkdir -p /tmp/gitsrc && (cd /tmp/gitsrc && curl -sSL https://github.com/git/git/archive/refs/tags/v$V.tar.gz | tar xz && cd git-$V &&
    make -j4 NO_CURL=1 NO_GETTEXT=1 NO_TCLTK=1 prefix=/opt/git-$V all install >/tmp/gitbuild.log 2>&1) || { echo "ERROR no Git"; echo "== end"; exit 1; }
fi
echo "git ready $(date)"
exec runuser -u runner -- env -i HOME=/home/runner USER=runner LOGNAME=runner PATH=/opt/git-$V/bin:/home/runner/.cargo/bin:/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TERM=xterm CARGO_HOME=/home/runner/.cargo RUSTUP_HOME=/home/runner/.rustup CARGO_TERM_COLOR=never bash /tmp/as-runner.sh "$branch" "$shard" "$with"
