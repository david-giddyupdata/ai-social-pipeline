# Security

## Reporting a problem

If you find something here that should not be public (a secret, password, token, email address, account ID, client
name, private URL, or local path) or a script that does something unsafe, please report it privately: open this
repository's **Security** tab and choose **Report a vulnerability**, or use the contact form at
https://giddyupdata.com/contact.html. Please do not open a public issue for these.

This is a one-person project. I aim to reply within a week; when teaching or traveling it can take longer. There is
no bug bounty.

## In scope

- Secrets, tokens, personal details, private client names, or live account identifiers committed by mistake anywhere
  in the repository.
- Safety regressions in `guarded_click()` that could allow a script to click a publishing button.

## Out of scope

- This is a worked example from a real workflow, not supported production software. Bugs unrelated to security or
  privacy can go in a regular issue.
- Vulnerabilities in third-party packages or social platforms. Report those to their maintainers.

## If you adapt this pipeline

- **Never commit secrets, tokens, or alert state.** Store credentials outside the repository and outside cloud-synced
  folders (`SOCIAL_SECRETS_FILE`, default `~/.ai-social-pipeline/secrets.json`), or wire `SOCIAL_SECRETS_HELPER` to
  your secrets manager or OS keyring.
- **Keep a dedicated browser profile.** Never point CDP automation at your everyday browser profile. Any local
  process that can reach the CDP port on `127.0.0.1` can act as the signed-in browser user.
- **Keep `guarded_click()` in place.** Never remove the publishing-button blocklist unless you intentionally accept
  unattended posting and have audited the consequences.
- **Keep reply-drafting tools disabled.** Public social comments are untrusted input and can contain prompt
  injections. Keep `<comment>` delimiters, disable CLI tools (`--tools ""`), and never auto-post replies.
- **Run `python -X utf8 build_repo.py --scan-only`** before pushing a fork or public copy.
