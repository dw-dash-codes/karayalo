# Architecture

Karaya Lo is one Django application with one PostgreSQL database. Pages are HTML from the server, with small scripts for photos, maps and forms. Everything important works without JavaScript, except choosing a point on a map.

```text
Browser
   |  HTTPS
Web server (Caddy) ---- item photos
   |
Django app: views -> services -> models -> PostgreSQL
                                             |
Worker: the same code, runs jobs ------------+---> email
```

## Where things are

| Folder | Contents |
|---|---|
| `karayalo/accounts` | People, joining, profiles, blocking, daily limits, data download and account deletion |
| `karayalo/community` | Settings for the community, money, and the home page |
| `karayalo/listings` | Items, photos, categories, calendars and search |
| `karayalo/rentals` | Requests, messages, handover, return and problems |
| `karayalo/trust` | Reviews, reports, appeals, suspensions and the record of moderator actions |
| `karayalo/notifications` | Emails, the job queue and the daily clean-up |
| `karayalo/demo` | Made-up data for development |
| `karayalo/images.py` | Checks and cleans every uploaded photo |
| `karayalo/templates` | All pages and emails |
| `assets/app.css` | Colours, type and components, built with Tailwind |
| `config` | Settings, web addresses and admin security |
| `deploy` | Files for a server with Docker |
| `tests` | Tests by area. `tests/browser` needs a browser. |

## One request, step by step

Omar presses **Approve** on a rental:

1. `rentals/views.py` finds the rental with `for_person(request.user)`, so a stranger gets "not found". It checks the form.
2. It calls `rentals.services.approve`. The service locks the item and then the rental, checks that the request is still open and that both people may rent, and reserves the days.
3. `change()` sets the new state and writes a line in the rental's history. It is the only function that changes a state.
4. `tell()` saves a job for the email. It is saved in the same transaction, so an email never goes out for something that did not happen.
5. The worker picks up the job a few seconds later and sends the email.

## Rules that keep it correct

- **Views do not decide.** Every rule is in a `services.py`. Pages, jobs and moderators call the same function, so none of them can skip a check.
- **The database prevents double booking.** Rentals and days blocked by the owner share the `CalendarHold` table. An exclusion constraint refuses two holds that overlap for one item, even if two approvals arrive together.
- **Locks have one order:** report, person, item, rental. Keep this order in new code. Otherwise two requests can wait for each other forever.
- **Save only what you changed.** Use `save(update_fields=[...])` for people and items. Saving the whole row can undo a suspension that a moderator made a moment earlier.
- **`User.objects.members()` and `Listing.objects.visible_to(person)`** decide who and what can be seen. Use them for every public list, or blocked and suspended people appear.
- **Jobs can run twice.** Each job first checks that it still applies.
- **Money is a whole number** in the currency's smallest unit, with the currency code next to it.
- **Places are rounded** to about one kilometre before they are saved.
- **Days** are calendar days in the community's time zone. Use `timezone.localdate()`.

## Photos

`images.py` opens each upload, makes it smaller and saves a new WebP file with a random name. That removes hidden data, such as where the photo was taken.

Item photos are public. Photos of a handover or return are private: they sit in other storage, and `rentals.views.photo` checks who is asking every time.

## How "close to you" works

There is no tracking and no map service that knows where people are.

1. **Items.** The owner taps a point on a map or presses **Use my location** when listing. The point is rounded to about one kilometre in the browser and again on the server, and only then saved.
2. **People.** A visitor's place is known only if they press **Use my location**, which makes the browser ask for permission, or if they listed an item before. A visitor's point is kept for that visit. We never guess a place from a network address.
3. **Distance.** `distance_from` in `listings/search.py` calculates the straight line between the two points in PostgreSQL. It is not the driving distance.
4. **Home page.** With a known place it shows items within the community's search radius, closest first. Otherwise it shows the newest ones and says "Just listed".
5. **Search.** Without a known place, distances are measured from the community's map centre, and the page says so.

The map itself comes from OpenFreeMap and is loaded only when someone opens it.

## Settings

`config/settings.py` reads everything that differs between installations from the environment. With `DEBUG=true` it starts a private PostgreSQL server in `.devdb`, prints emails in the terminal and allows `load_demo`. Without it, the app refuses to start with a weak `SECRET_KEY`.

## Add a rule: a short recipe

1. Add or change the requirement in [SPEC.md](SPEC.md).
2. Write a test named after its ID, such as `test_r8_...`.
3. Change the service, then the page.
4. If it changes the database, run `uv run python manage.py makemigrations` and include the new file.
