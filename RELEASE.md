# Releasing Eero MCP

Every stable release needs an annotated Git tag on a tested `main` commit, verified Docker images and a published [GitHub Release](https://github.com/st3fan/eero-mcp/releases) with notes. A merge does not authorize a release. Publishing does not deploy the server.

## 1. Choose the version

Use [Semantic Versioning](https://semver.org/) (`MAJOR.MINOR.PATCH`). Each number is a nonnegative integer without leading zeros. Choose the highest applicable bump and reset the numbers to its right to zero.

| Change | During initial development | From 1.0.0 onward |
| --- | --- | --- |
| Compatible fix, such as correcting an error message | 0.1.2 → 0.1.3 | 1.2.3 → 1.2.4 |
| Compatible feature, such as adding a tool | 0.1.2 → 0.2.0 | 1.2.3 → 1.3.0 |
| Breaking change, such as removing a tool or requiring a new argument | 0.1.2 → 0.2.0 | 1.2.3 → 2.0.0 |

Choose `1.0.0` when ready to commit to a stable public interface. Call out breaking changes and migration steps even during `0.x`.

For example, project version `0.1.0` maps to Git tag `v0.1.0`, a GitHub Release on that tag and images `ghcr.io/st3fan/eero-mcp:0.1.0` and `:latest`. The [workflow](.github/workflows/checks.yml) accepts only stable `vX.Y.Z` tags for publication. SemVer permits suffixes such as `-rc.1` and `+build.2`, but those tags publish no images. Pushes to `main` publish only `:develop`.

## 2. Prepare the candidate and get approval

From a clean checkout with Git, authenticated GitHub CLI and uv, substitute the proposed version below. Keep the same shell for the remaining steps.

```sh
version=0.1.0
tag="v$version"
git fetch origin main --tags
sha=$(git rev-parse origin/main)
git show -s --format='%H %s' "$sha"
git tag --list "$tag"
gh release list
gh run list --workflow checks.yml --event push --commit "$sha" \
  --json databaseId,headBranch,headSha,conclusion,url
```

- Confirm the version advances the previous release, the tag is unused and the `main` run for this exact SHA succeeded. Stop on any failed command or missing check.
- Inspect `git show "$sha:pyproject.toml"` and `git show "$sha:uv.lock"`. Both `eero-mcp` versions must match `$version`. If needed, update the project version and run `uv lock` in a separate reviewed PR, then select the new tested commit.
- Review changes since the previous tag. Verify claims against the candidate. For a tool count, run `tools/list` on that checkout and count distinct names across all pages. Issue and PR counts do not measure tools.
- Save the draft notes outside the checkout and set `notes` to that file's path. Propose the SHA, successful run, version, title and notes together. **Wait for explicit release approval before tagging.** If the candidate changes, repeat the checks and approval.

### GitHub Release template

Title: `Eero MCP vX.Y.Z: short summary`. For the first release use `Initial release` as the summary, describe the available features and omit the comparison link. Otherwise replace both tags in the link. Remove unused sections.

```markdown
## Highlights
What can owners or agents do now?

## Changes
- Describe each user-visible change and link its PR.

## Upgrading
List breaking changes, affected clients and migration steps.

Docker image: `ghcr.io/st3fan/eero-mcp:X.Y.Z`

[Full changelog](https://github.com/st3fan/eero-mcp/compare/vPREVIOUS...vX.Y.Z)
```

## 3. Push only the approved tag

Confirm `$sha` still contains the approved full commit ID. Use that ID even if your working branch has moved.

```sh
git tag -a "$tag" "$sha" -m "Eero MCP $tag" &&
  git push origin "refs/tags/$tag"
git ls-remote origin "refs/tags/$tag^{}"
```

The remote tag must resolve to `$sha`. Never move, overwrite or reuse a published tag.

## 4. Verify the tag build

The tag push starts the build. Find the **tag** run, distinct from the `main` run on the same SHA:

```sh
gh run list --workflow checks.yml --event push --commit "$sha" \
  --json databaseId,headBranch,headSha,conclusion,url
```

Set `run` to the `databaseId` whose `headBranch` equals `$tag` and whose `headSha` equals `$sha`. Wait for it to appear if necessary.

```sh
gh run watch "$run" --exit-status
gh run view "$run" --log | grep 'ghcr.io/st3fan/eero-mcp:.* → sha256:'
```

Require successful `check` and `publish` jobs. In **Verify published digests**, confirm that `:$version` and `:latest` both match the build's SHA-256 digest. A skipped publish job is incomplete.

If anything fails, stop before announcing the release. Inspect the existing run, remote tag and registry state before retrying. If the code needs a fix, use a new version and obtain fresh approval.

## 5. Publish the GitHub Release

Use the approved title and notes file. `--verify-tag` prevents GitHub from creating a missing tag on another commit.

```sh
gh release create "$tag" --verify-tag --latest \
  --title "${title:?Set the approved release title}" \
  --notes-file "${notes:?Set the approved notes path}"
gh release view "$tag" --json tagName,name,body,isDraft,isPrerelease,url
```

Confirm the tag, title and rendered notes at the returned URL. Both `isDraft` and `isPrerelease` must be false. If creation fails or times out, check for an existing release before retrying. Share the verified release URL and versioned image with users.
