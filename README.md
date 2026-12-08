# setup-zig

A GitHub Action that installs a Zig toolchain, verified against the Zig Software
Foundation's signing key, and caches the packages your builds depend on.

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

- **Toolchain** (`cache-toolchain`, default on): the unpacked toolchain, per
  version, OS and architecture.
- **Packages** (`cache-packages`, default on): the global cache's `p/`
  directory, which holds every package a build fetches. The key is a hash of
  the dependency hashes in the repository's `build.zig.zon` files, so it
  changes only when a dependency does. With it restored, `zig build` needs no
  network to resolve dependencies, so hosts like Codeberg being slow or down
  don't fail builds. A miss restores the latest saved set and adds to it.

The action sets `ZIG_GLOBAL_CACHE_DIR` to a directory under the runner's temp
unless it is already set. Build output (`.zig-cache`, the rest of the global
cache) is not cached.

Caches are saved at the end of a successful job.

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
| `fetch` | `''` | Directories to fetch dependencies in. |
| `fetch-attempts` | `3` | Attempts per `fetch` directory. |

## Outputs

| Output | |
|---|---|
| `version` | The Zig version installed. |
| `zig-dir` | Directory containing `zig`. |
| `cache-hit` | Whether the toolchain came from the cache. |

## Requirements

GitHub-hosted runners have everything needed. Self-hosted runners need bash,
curl, Python 3.6 or later, `tar` with xz support, and on Windows `unzip`, `7z`
or PowerShell.

## License

Apache-2.0.

[mirrors]: https://ziglang.org/download/community-mirrors/
