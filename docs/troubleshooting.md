# When something does not work

First look at the message. In development it is in the terminal where the site runs. On a server it is in `docker compose logs --tail 100 app` or `worker`.

## On your computer

| You see | Reason | Do this |
|---|---|---|
| A page without colours or layout | The styles are not built yet | `uv run python manage.py tailwind build`, then reload |
| `relation "..." does not exist` or `column ... does not exist` | The database is older than the code, often after a `git pull` | `uv run python manage.py migrate` |
| `No module named ...` | A new dependency was added | `uv sync` |
| `That port is already in use` | Another program, or an old copy of the site, uses port 8000 | Stop it, or run `uv run python manage.py tailwind runserver 8001` |
| No email with a sign-in code | Emails are not sent in development | Look for the code in the terminal where the site runs |
| `The demo is already loaded` | You ran `load_demo` twice | Sign in as `zara@example.org` |
| No reminder emails | The worker is not running | `uv run python manage.py run_jobs --loop` in a second terminal |
| No **Use my location** button works | Browsers share a location only on `localhost` or over HTTPS | Open the site as <http://localhost:8000>, not by IP address |
| `/admin/` asks for two-factor sign-in | Everyone with that role needs it | Scan the code with any authenticator app |
| `/moderation/` is "not found" | You are not a moderator, or you are signed in as someone else | Sign in as `operator@example.org` |

**Start again from nothing.** Stop the site, delete the `.devdb` folder, and run `migrate` and `load_demo` again. This removes all local data and nothing else.

## In the tests

| You see | Do this |
|---|---|
| Many errors about duplicate rows or missing tables | An earlier run was stopped halfway. Run `uv run pytest -n auto --create-db` |
| `Build the styles first` | `uv run python manage.py tailwind build` |
| `Executable doesn't exist` in browser tests | `uv run playwright install chromium`, or add `--browser-channel chrome` |
| `makemigrations --check` fails on GitHub | You changed a model. Run `uv run python manage.py makemigrations` and add the new file |
| A test fails only on GitHub | Run that test alone with `uv run pytest path/to/test.py -k name`, and say in the pull request what you found |

## On a server

The [hosting guide](hosting.md#4-start-it) lists problems during the first start. After that:

| You see | Do this |
|---|---|
| Nobody gets emails | Open **Jobs** in the admin site. A failed job shows the error from the email service. |
| `CSRF verification failed` | `DOMAIN` in `.env` must be exactly the address people use |
| Everyone is told to wait before signing in | `TRUSTED_PROXY_COUNT` is wrong, so all visitors look like one person |
| Photos are missing after a move | Restore the photo backup as well as the database |

## How to find a bug

1. Repeat it with the demo data and write down each step.
2. Find the page in the terminal, such as `GET /rentals/.../`. The address leads to a line in a `urls.py`, and that leads to the view.
3. The view calls a service. The rule that went wrong is almost always in a `services.py`.
4. Write a test that shows the bug and fails. Then fix the code until it passes.

The [architecture guide](architecture.md) shows one request from start to end.

## Ask for help

Open an issue with the **Something does not work** form. Include the whole error message, your operating system, and what you tried. Remove real names, addresses, photos and keys first.
