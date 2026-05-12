# Contributing to Replayd

Thanks for your interest in contributing. Replayd is an open protocol and reference implementation, governed under the invariants in [`CHARTER.md`](./CHARTER.md).

## Developer Certificate of Origin (DCO)

Every commit must be signed off under the [Developer Certificate of Origin](https://developercertificate.org/) (DCO). This is a lightweight, per-commit declaration that you have the right to submit the change. We do **not** use a Contributor License Agreement (CLA), and we never will — see Charter invariant I-2.

To sign off a commit, add `Signed-off-by: Your Name <you@example.com>` to the commit message. Git can do this automatically:

```sh
git commit -s -m "your message"
```

The name and email must be real; the email must match your GitHub account.

A CI check enforces DCO sign-off on every commit in every pull request.

## Code contributions

1. Open an issue describing the change before opening a PR for anything non-trivial. This avoids wasted work.
2. Fork, branch, write the change, sign off every commit.
3. Run the test suite locally. PRs must be green in CI.
4. Open a PR against `main`. Smaller PRs are easier to review.
5. PRs require at least one maintainer approval to merge.

## Spec contributions

Spec changes follow the RFC process described in [`SPEC-GOVERNANCE.md`](./SPEC-GOVERNANCE.md). In summary:

1. Copy `spec/rfcs/0000-template.md` to `spec/rfcs/NNNN-short-name.md` (use the next available number).
2. Fill in the template.
3. Open a PR. The PR description should be a one-paragraph summary; the substance lives in the RFC document.
4. Discussion happens in the PR.
5. The RFC is merged after the public comment period and TSC review.

Implementations of an RFC are not required to land in the same PR as the RFC itself, but the RFC must mark its implementation status (`draft`, `accepted`, `implemented`).

## Code of Conduct

This project adheres to the [Contributor Covenant](./CODE_OF_CONDUCT.md). By participating, you agree to uphold it.

## Security

Please report security vulnerabilities privately. See [`SECURITY.md`](./SECURITY.md).
