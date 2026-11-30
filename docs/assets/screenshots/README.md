# Telegram Screenshot Guide

No authentic screenshots are committed yet. This directory is reserved for real captures of the
running application. Do not add mockups, generated UI or screenshots from an unrelated bot.

## Screens to capture

1. Main menu after `/start`.
2. Ordinary conversation response.
3. Task creation card.
4. Execution progress card.
5. Approval request with a safe synthetic action.
6. Completed task/report card.
7. `/usage` statistics.
8. `/provider` or `/doctor` diagnostics without secrets.

## Safe capture procedure

- Use a disposable local project and synthetic commands.
- Use a test bot/token that can be revoked after capture.
- Keep the owner ID, usernames, chat title, repository URL and filesystem paths out of frame.
- Do not capture prompts, logs, diffs, environment variables or provider responses containing
  confidential data.
- Prefer the compact presentation mode; avoid debug detail unless the screenshot specifically
  documents diagnostics.
- Crop or redact notification bars and unrelated desktop content.
- Re-check the image at full resolution, not only a thumbnail.

## Never include

- API keys, bot tokens, GitHub tokens or passwords.
- Telegram owner ID or personal usernames.
- Private repository names, branches, remotes or commit hashes if sensitive.
- Absolute filesystem paths containing a username.
- Raw prompts, model reasoning, private messages or confidential source code.
- Provider account IDs, billing data or quota details.

## File naming

Use descriptive lowercase names such as:

```text
telegram-main-menu.png
telegram-task-progress.png
telegram-usage.png
```

Add image dimensions and capture context in the pull request or documentation update. If any
confidential information is discovered after committing, remove the image and rotate the exposed
credential immediately.

## Current status

Screenshots are intentionally deferred until authentic captures can be produced and reviewed.
The README links to this guide rather than presenting fabricated images.
