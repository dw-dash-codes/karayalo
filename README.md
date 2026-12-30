# Karaya Lo

**Got extra? Rent it out.** "Karaya Lo" is Urdu for "rent it".

Open-source software that lets people in one community rent useful things from each other.

A person lists something they rarely use, such as a suit, a speaker or a barbecue grill. Someone nearby rents it for a few days, collects it and brings it back. Any city, neighbourhood or university can run its own copy.

| Rent out what you rarely use | See the full cost | Know what happens next |
|---|---|---|
| ![The home page: Got extra? Rent it out.](docs/images/home.png) | ![A suit with chosen dates, showing the rent, the deposit and the total](docs/images/item.png) | ![A rental page that shows the next step](docs/images/rental.png) |

The items and people in these pictures come from the demo.

**Status: version 0.1, early.** Everything needed for a complete rental works. No real community has used it yet, and nobody outside the project has reviewed its security. The [changelog](CHANGELOG.md) lists what works and what is missing.

## How a rental works

1. The borrower picks dates, sees the rent and the refundable deposit, and sends a request.
2. The owner approves it. The dates are now reserved, and nobody else can book them.
3. They meet. One records the handover with photos, and the other confirms it.
4. The borrower brings the item back, and both confirm the return the same way.
5. Both can review each other. Neither sees the other's review before writing their own.

Karaya Lo never holds money. People pay each other when they meet. If something goes wrong, a moderator can look at the photos and suspend an account, but cannot get money back.

## Try it on your computer

You need [Git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/). You do not need Python, Node.js or a database, because uv installs what is missing.

Run these commands one after another:

```sh
git clone https://github.com/dw-dash-codes/karayalo.git
cd karayalo
cp .env.example .env
uv sync
uv run python manage.py migrate
uv run python manage.py load_demo
uv run python manage.py tailwind build
uv run python manage.py tailwind runserver
```

The first run downloads several hundred megabytes, so give it a few minutes.

Open <http://localhost:8000>. Sign in as `zara@example.org`, who has a request waiting and an overdue item. The sign-in code appears in the terminal.

`load_demo` adds six made-up people, twelve items and twelve rentals at different stages. [CONTRIBUTING.md](CONTRIBUTING.md) describes them.

## Run it for your community

[Hosting](docs/hosting.md) takes you from an empty server to a site with HTTPS, email and backups. [Running a community](docs/running-a-community.md) is for the people who look after it: settings, moderators, reports and disputes.

**One copy serves one place.** A community has one currency, one time zone and one map centre, because people meet to hand things over. A second city or another country runs its own copy with its own name and settings.

## Documentation

| Read this | To |
|---|---|
| [CONTRIBUTING.md](CONTRIBUTING.md) | Change the code, translate or report a bug |
| [docs/hosting.md](docs/hosting.md) | Put it on a server, back it up and update it |
| [docs/running-a-community.md](docs/running-a-community.md) | Change settings, moderate and settle disputes |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Solve common problems and find a bug |
| [docs/architecture.md](docs/architecture.md) | Learn how the code is organised and why |
| [docs/SPEC.md](docs/SPEC.md) | See every requirement and the plan |
| [SECURITY.md](SECURITY.md) | Report a security problem in private |

## License

[AGPL-3.0-or-later](LICENSE). You may use, change and sell this software. If you change it and run it for other people, you must offer them your changed source code. Set `SOURCE_CODE_URL` to add that link to every page.

The license covers the code. It does not cover the name "Karaya Lo" or its logo, so give your own community its own name.

The fonts, the map library and their licenses are in `karayalo/static`. The photos come from Unsplash and have [their own license and credits](karayalo/static/img/photos/CREDITS.md).
