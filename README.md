# setup-zig

A GitHub Action that installs a Zig toolchain, verified against the Zig Software
Foundation's signing key, and caches the packages and build output your builds
use.

It is a composite action: shell and Python, with no Node runtime of its own.

```yaml
- uses: zz-iot/setup-zig@v1
  with:
    version: 0.17.1
```

## Versions

`version` accepts:

- a release: `0.17.1`, `0.13.0`, `0.9.1`;
- a dev build: `0.18.0-dev.1452+1261d08ff`;
- `latest`, the newest release;
- `master`, the newest dev build;
- nothing, which reads `minimum_zig_version` from `build.zig.zon` (or `zon-path`)
  and falls back to `latest`.

Any version on ziglang.org works on Linux, macOS and Windows, x86_64 and
aarch64. Releases before 0.14.1 name their downloads OS first; the action knows
both forms. Only recent dev builds stay on ziglang.org.

## Downloads and verification

The action tries up to four [community mirrors][mirrors] in random order, then
ziglang.org, as the Zig project asks of automated tools. It keeps the first
download whose minisign signature verifies against the Zig Software Foundation
key and whose signed comment names the file it asked for, so a mirror can't
substitute another file or an older signed one. `mirror` pins a single mirror
(still falling back to ziglang.org).

## Caching

Three caches, each saved at the end of a successful job:

- **Toolchain** (`cache-toolchain`, default on): the unpacked toolchain, per
  version, OS and architecture.
- **Packages** (`cache-packages`, default on): the global cache's `p/`
  directory, which holds every package a build fetches. The key is a hash of
  the dependency hashes in the repository's `build.zig.zon` files, so it
  changes only when a dependency does. With it restored, `zig build` needs no
  network to resolve dependencies, so hosts like Codeberg being slow or down
  don't fail builds. A miss restores the latest saved set and adds to it.
- **Build output** (`cache-build`, default on): everything else in the global
  cache. The action points `ZIG_LOCAL_CACHE_DIR` at the global cache so every
  build in the job shares it, and each job restores the output its last run
  saved, so unchanged code isn't recompiled. Each job of each workflow, and
  each matrix entry, keeps its own cache; `cache-build-key` overrides that
  name, for example to share one cache between jobs. A restored cache over
  `cache-build-size-limit` MiB (default 2048) is cleared before the build so
  the job saves a fresh one; packages are kept.

The action sets `ZIG_GLOBAL_CACHE_DIR` to a directory under the runner's temp,
and `ZIG_LOCAL_CACHE_DIR` to the same directory, unless they are already set.

Every run saves a new build cache per job. GitHub evicts the least recently
used caches once a repository passes its cache quota; with many Zig jobs,
lower `cache-build-size-limit` or turn `cache-build` off for jobs that gain
little from it.

## Fetching with retries

`fetch` lists directories (one per line) to run `zig build --fetch` in before
your build, retrying failures `fetch-attempts` times (default 3). On a cache
miss this rides out flaky package hosts; on a hit it needs no network.

```yaml
- uses: zz-iot/setup-zig@v1
  with:
    version: 0.17.1
    fetch: |
      .
      packages/c-api
```

## Inputs

| Input | Default | |
|---|---|---|
| `version` | `''` | See [Versions](#versions). |
| `zon-path` | `build.zig.zon` | Read when `version` is empty. |
| `mirror` | `''` | Download from this mirror, then ziglang.org. |
| `cache-toolchain` | `true` | Cache the toolchain. |
| `cache-packages` | `true` | Cache fetched packages. |
| `cache-build` | `true` | Cache build output per job. |
| `cache-build-key` | `''` | Build cache name; empty derives one from the workflow, job and matrix. |
| `cache-build-size-limit` | `2048` | MiB past which a restored build cache is cleared; 0 for no limit. |
| `fetch` | `''` | Directories to fetch dependencies in. |
| `fetch-attempts` | `3` | Attempts per `fetch` directory. |

## Outputs

| Output | |
|---|---|
| `version` | The Zig version installed. |
| `zig-dir` | Directory containing `zig`. |
| `cache-hit` | Whether the toolchain came from the cache. |
| `build-cache-hit` | Whether a build cache was restored. |

## Requirements

GitHub-hosted runners have everything needed. Self-hosted runners need bash,
curl, Python 3.6 or later, `tar` with xz support, and on Windows `unzip`, `7z`
or PowerShell.

## License

Apache-2.0.

[mirrors]: https://ziglang.org/download/community-mirrors/
