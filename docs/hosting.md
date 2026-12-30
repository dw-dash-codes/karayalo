# Put Karaya Lo on a server

This guide takes you from an empty Linux server to a working site with HTTPS, email and backups. You type commands, but you do not need to know Python.

## What you need

- **A server** with a recent Linux, such as Ubuntu 24.04, and at least 2 GB of memory. You can sign in to it with SSH.
- **A domain name**, such as `share.example.org`.
- **An email service** that gives you an API key ([Resend](https://resend.com/)) or SMTP details. People sign in with a code by email, so the site is useless without it. Many servers block SMTP. If yours does, use Resend.

## 1. Prepare the server

1. At the company where you bought the domain, add an `A` record that points your site's name to the server's IP address.
2. Install Docker with [the official steps for your system](https://docs.docker.com/engine/install/). Check it with `docker compose version`.
3. Open ports 80 and 443 in the firewall. On Ubuntu:

```sh
sudo ufw allow OpenSSH
sudo ufw allow 80
sudo ufw allow 443
sudo ufw enable
```

## 2. Get Karaya Lo

Copy the address from the green **Code** button of the repository, then:

```sh
git clone PASTE_THE_ADDRESS_HERE karayalo
cd karayalo
cp deploy/env.example .env
chmod 600 .env
```

## 3. Fill in the settings

Create two random texts. Run this twice and keep both results:

```sh
openssl rand -hex 32
```

Open `.env` with `nano .env` and fill in:

| Setting | What to enter |
|---|---|
| `DOMAIN` | Your site's name without `https://`, such as `share.example.org` |
| `SECRET_KEY` | The first random text |
| `POSTGRES_PASSWORD` | The second random text. You cannot change it here after the first start. |
| `DEFAULT_FROM_EMAIL` | The sender, such as `Campus Share <hello@example.org>`. Your email service must allow this address. |
| `RESEND_API_KEY` | Your key, if you use Resend |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | Your SMTP details, if you do not use Resend |

Keep a copy of `.env` in a password manager. You can restore a backup without the old `SECRET_KEY`, but then everyone has to sign in again, and a suspended person who deleted their account could join again.

## 4. Start it

```sh
docker compose up -d --build --wait
```

The first start takes a few minutes. Then test the email service with your own address:

```sh
docker compose exec app python manage.py sendtestemail you@example.org
```

If the email arrives, open your site in a browser. The HTTPS certificate appears by itself within a minute.

**If something is wrong,** read the messages of the part that fails. The parts are `app`, `worker`, `web` and `db`:

```sh
docker compose ps
docker compose logs --tail 50 app
```

| You see | Do this |
|---|---|
| `uses a development-only email backend` | Fill in the email settings in `.env`, then start again |
| `Set SECRET_KEY to a random text` | `SECRET_KEY` is empty or shorter than 32 characters |
| The browser warns about the certificate | Check that the domain points to this server and that port 80 is open, then read the log of `web` |
| `Bad Request (400)` | `DOMAIN` does not match the address in your browser |

## 5. Make yourself the operator

```sh
docker compose exec app python manage.py create_operator you@example.org
```

Open `/admin/` on your site, sign in with that address and set up two-factor sign-in with an authenticator app. Save the recovery codes. Then continue with [Running a community](running-a-community.md).

## 6. Set up backups

This saves the database and all photos in the `backups` folder and keeps two weeks:

```sh
sh deploy/backup.sh
```

To do it every night at 03:15, run `crontab -e` and add this line with your own folder:

```text
15 3 * * * cd /home/you/karayalo && sh deploy/backup.sh
```

**Copy the backups to another place**, because a backup on the same server is lost together with the server. They hold private data, so encrypt them or use storage that only you can open.

### Restore a backup

Try this once on a second server before real people join. A backup you never restored may not work.

```sh
docker compose up -d --wait db
docker compose stop app worker
docker compose exec -T db pg_restore -U karayalo -d karayalo --clean --if-exists --exit-on-error < backups/NAME.dump
docker compose run --rm -T app tar -C /data -xz < backups/NAME-photos.tar.gz
docker compose up -d --wait
```

A restored copy also brings back people who deleted their account after the backup was made. Their deletion runs again by itself if it was already waiting. If it was requested later, delete them again.

## Update

Read the [changelog](../CHANGELOG.md) first. Then make a backup, get the new version and start it:

```sh
sh deploy/backup.sh
git pull
docker compose up -d --build --wait
docker image prune -f
```

On GitHub, choose **Watch**, **Custom**, **Security alerts** and **Releases** on the repository. The software does not tell you about new versions yet.

## Keep it safe

- Update the server itself, for example with Ubuntu's `unattended-upgrades`.
- Sign in to the server with an SSH key and turn off passwords.
- Give operator access to as few people as possible.
- Never let a web server show the `private` storage. It holds photos from handovers and returns.
- Set `SOURCE_CODE_URL` in `.env` if you changed the code. The license asks for it.

## Without Docker

You need Python 3.12 or newer, PostgreSQL, and a web server such as Caddy or nginx in front. `Dockerfile`, `deploy/start.sh` and `compose.yaml` show every step. Take care of these points:

- Run `python manage.py run_jobs --loop` all the time. If your host cannot, run `python manage.py run_jobs` every few minutes. Without it, nobody gets reminders and no account is ever deleted.
- Set `TRUSTED_PROXY_COUNT` to the number of proxies in front of the app. With a wrong number, the limits on sign-in attempts count everyone as one person, or can be avoided.
- Your proxy must set `X-Forwarded-For` and `X-Forwarded-Proto` itself and not trust what visitors send.
- Photos go to the folders in `MEDIA_ROOT` (public) and `PRIVATE_MEDIA_ROOT` (never public), or to any S3-compatible service. `.env.example` lists the settings. We have not tested S3 storage with a real service yet.
