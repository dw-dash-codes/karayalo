# Contributing

Bug reports, translations, design ideas, documentation and code are all welcome. Everyone here follows the [code of conduct](CODE_OF_CONDUCT.md).

Found a security problem? Report it in private. [SECURITY.md](SECURITY.md) says how.

## Before you write code

- **Small fix:** open a pull request.
- **New feature or changed behaviour:** open an issue first, so that nobody builds something that does not fit. The [specification](docs/SPEC.md) says what version 1 includes and leaves out.
- **Looking for something to do:** pick an issue labelled [`good first issue`](https://github.com/dw-dash-codes/karayalo/issues?q=is%3Aissue+state%3Aopen+label%3A%22good+first+issue%22) and say in a comment that you are working on it.

We aim to answer every issue and pull request within three days.

## Set up

Follow "Try it on your computer" in the [README](README.md). `tailwind runserver` rebuilds the styles whenever you change a template or `assets/app.css`. The development database lives in the `.devdb` folder. To start again from nothing, stop the server and delete that folder.

On Windows, run the commands in PowerShell. On other systems, use any terminal.

### The demo

Sign in with any of these addresses. The code appears in the terminal where the site runs.

| Address | What you can try |
|---|---|
| `ayesha@example.org` | Approve or decline a request, and confirm a handover |
| `bilal@example.org` | A reserved rental with messages |
| `maria@example.org` | Items out on loan |
| `daniel@example.org` | The owner's side of a dispute |
| `zara@example.org` | A request that waits, and an overdue item to return |
| `hamza@example.org` | A tent on loan to Hamza, and Hamza's own chairs, which are overdue |
| `operator@example.org` | The admin site at `/admin/`, and a dispute and a report at `/moderation/` |

The operator needs two-factor sign-in, as on a real site. Open `/admin/` and scan the code with any authenticator app.

Reminders and other emails need the background worker. Run it in a second terminal:

```sh
uv run python manage.py run_jobs --loop
```

## Your first pull request

1. Press **Fork** on GitHub, then clone your copy.
2. Make a branch with a short name: `git switch -c price-for-a-week`
3. Write a test that fails without your change, then make the change.
4. Run the checks below.
5. Commit with `git commit -s`, push, and open a pull request. Say what changes and how you checked it.

Stuck? [Troubleshooting](docs/troubleshooting.md) covers common errors and how to track down a bug. You can also open a draft pull request and ask there.

## Check your changes

```sh
uv run ruff check .
uv run ruff format .
uv run pytest -n auto
```

If you changed a page, a script or the styles, also run the browser tests:

```sh
uv run python manage.py tailwind build
uv run playwright install chromium
uv run pytest -m browser -n 2
```

If you have Chrome or Edge, you can skip the `playwright install` download and add `--browser-channel chrome` or `--browser-channel msedge` to the last command.

GitHub runs all of this again on your pull request.

## What we look for

- **Rules live in `services.py`.** Pages and jobs call services. [The architecture guide](docs/architecture.md) explains why.
- **Every rule has a test.** Requirements have IDs such as `R5`, and tests carry the ID in their name. A page that shows private data has a test in which the wrong person opens it.
- **Plain words.** Interface text is short English that a newcomer understands. Put it in `{% translate %}` or `gettext` so that it can be translated.
- **Pages work on a phone.** Start at 360 pixels wide. Check that the keyboard reaches everything.
- **Few dependencies.** Say in the pull request why a new one is worth it.
- **No real data.** Never put real names, addresses, photos or keys in code, tests or screenshots.

Changes to sign-in, permissions, rental states or personal data get a slower and more careful review.

## Sign your commits

Add `-s` when you commit:

```sh
git commit -s -m "Show the price for seven days"
```

This adds a line with your name and email. It says that you wrote the change, or may share it, under this project's license. The full text is the [Developer Certificate of Origin](https://developercertificate.org/). You keep the copyright to your work.

You may use AI tools. You are responsible for what you submit, so read it, test it and be able to explain it.
