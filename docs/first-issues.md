# First issues

Drafts for the first public issues. Post them on GitHub when the repository is public, then delete this file so that there is only one list.

Create these labels first: `good first issue`, `help wanted`, `needs design`, `needs discussion`, `needs no code`, `translation`, and one for each code area: `accounts`, `community`, `listings`, `rentals`, `trust`, `notifications`.

Every issue was compared with the code on 30 December 2026 and is still open.

---

## 1. Show the price for 3 and 7 days on an item

**Labels:** `good first issue`, `listings`

**Problem.** An item page shows only the price for one day. Most rentals last a few days, so people have to choose dates before they can compare.

**Expected result.** Below the daily price, the page shows the rent for 3 and 7 days, such as "3 days Rs 3,000, 7 days Rs 7,000". It leaves out a length that the owner does not allow (`min_days`, `max_days`), and shows nothing for free items.

**Where to look.** `karayalo/listings/models.py`, `karayalo/templates/listings/detail.html`, `tests/test_listings.py`

**How to test.** Load the demo and open the suit. Add a test for an item with `max_days` of 5.

---

## 2. Say what to do when the sign-in email cannot be sent

**Labels:** `good first issue`, `accounts`

**Problem.** If the email service is down, asking for a sign-in code shows the general "Something went wrong" page. The person does not know whether to wait for the code.

**Expected result.** The sign-in page opens again with a message such as "We could not send the email. Try again in a few minutes." The error is still written to the log, so that the operator sees it.

**Where to look.** `karayalo/accounts/adapter.py` (`send_mail`), `karayalo/templates/account/request_login_code.html`, `tests/test_accounts.py`

**How to test.** Replace the email backend in a test with one that raises an error, and ask for a code. Check joining as well, which sends the same email.

---

## 3. Let moderators replace an offensive name

**Labels:** `good first issue`, `trust`

**Problem.** Hiding a reported profile removes its text and photo, but the name stays. Only an operator can change the name, in the admin site.

**Expected result.** When a moderator hides a profile, they can tick "Replace the name too". The name becomes "Member". The person gets the usual email with the reason, and can choose a new name.

**Where to look.** `hide` in `karayalo/trust/services.py`, `karayalo/trust/forms.py`, `karayalo/templates/trust/report_detail.html`, `tests/test_trust.py`

**How to test.** Load the demo, report a profile and decide it as the operator. Test that hiding without the tick keeps the name.

---

## 4. Print a summary of a rental

**Labels:** `good first issue`, `rentals`

**Problem.** Some people want the agreement on paper when they meet. Printing a rental page now includes the menu, buttons and the whole conversation.

**Expected result.** Printing a rental gives one or two clean pages with the item, both names, the dates, rent, deposit, meeting place and the condition records with photos. The menu, buttons and messages are left out.

**Where to look.** `assets/app.css` (add `@media print`), `karayalo/templates/rentals/detail.html`

**How to test.** Open a rental from the demo and use the print preview of your browser. Add a picture of it to the pull request.

---

## 5. Add a dark theme

**Labels:** `help wanted`, `needs design`

**Problem.** The site is always light, which is unpleasant at night on a phone.

**Expected result.** The site follows the setting of the device. All colours come from the existing variables. Text contrast stays at 4.5:1 or better.

**Where to look.** `assets/app.css` (the colours are at the top), `karayalo/templates/base.html` (`theme-color`), `tests/browser/test_accessibility.py`

**How to test.** Run the accessibility tests in both colour schemes. Playwright can switch with `color_scheme="dark"`. Post your colours in the issue before you change every page.

---

## 6. Translate the interface into your language

**Labels:** `help wanted`, `translation`

**Problem.** The interface is only in English. All texts already go through Django's translation system, but no other language exists yet.

**Expected result.** The first new language works from start to finish: pages, emails and dates. The person's browser chooses the language. A short guide in `CONTRIBUTING.md` lets the next translator do the same without asking.

**Where to look.** `LANGUAGES` in `config/settings.py`, a new folder `karayalo/locale`

**How to test.** Say in a comment which language you take. `makemessages` needs the GNU gettext tools. Right-to-left languages are welcome: the page direction is set already, but nobody has tried it.

---

## 7. Try the main journeys with a screen reader

**Labels:** `help wanted`, `needs no code`

**Problem.** The automated checks pass, but nobody has used the site with a screen reader. Automated checks miss many real problems.

**Expected result.** A comment that lists what was confusing or impossible, with the screen reader, browser and page. We turn each problem into its own issue.

**Where to look.** None. You need your own copy with the demo, see the README.

**How to test.** Try these with NVDA, VoiceOver, TalkBack or Orca: join, find an item for certain dates, send a request, approve a request, and record a handover.

---

## 8. Export your rentals to a calendar app

**Labels:** `help wanted`, `rentals`

**Problem.** People forget handovers and returns. They already look at the calendar on their phone.

**Expected result.** A rental page offers "Add to calendar", which downloads an `.ics` file with the first and last day as events. It includes the item, the other person's name and the meeting place.

**Where to look.** `karayalo/rentals/views.py`, `karayalo/rentals/urls.py`, `karayalo/templates/rentals/detail.html`, `tests/test_rentals.py`

**How to test.** Import the file into two calendar apps. Test that a stranger gets "not found", and that commas and line breaks in a meeting place are escaped. Please write the small file by hand and do not add a dependency.

---

## 9. Give each community its own logo and colour

**Labels:** `help wanted`, `needs design`, `community`

**Problem.** Operators can change the name but not the look, so all communities look the same. Requirement O1 in the specification promises a logo and a colour.

**Expected result.** The community settings have a logo and one main colour. The logo replaces the name in the header, and the name stays as its description. The settings refuse a colour that makes text hard to read.

**Where to look.** `karayalo/community/models.py`, `karayalo/community/admin.py`, `karayalo/templates/base.html`, `karayalo/images.py`, `config/settings.py` (the Content Security Policy blocks inline styles)

**How to test.** Upload the logo through `images.py`, like every other picture. Say in the issue how you plan to set the colour without weakening the security policy.

---

## 10. Tell operators when a newer version exists

**Labels:** `help wanted`, `community`

**Problem.** An operator who does not follow the repository never hears about a security fix.

**Expected result.** Once a day, the worker reads the public list of releases. If a newer version exists, the first page of the admin site says so and links to the notes. The request sends nothing about the community. A setting turns it off.

**Where to look.** `karayalo/notifications/tidy.py` (runs once a day), `config/admin.py`, `config/settings.py`

**How to test.** Do not contact the network in tests. Cover a newer version, the same version, no answer, and an answer that makes no sense.

---

## 11. Make photos of hidden items unavailable

**Labels:** `help wanted`, `trust`

**Problem.** When a moderator hides an item, its pages disappear. Its photos still open for someone who saved the exact address of a picture.

**Expected result.** After an item is hidden, its old photo addresses stop working within a minute. The owner and moderators can still see the photos. If the item is shown again, the photos work again.

**Where to look.** `hide` and `show_again` in `karayalo/trust/services.py`, `karayalo/listings/models.py`, `karayalo/rentals/views.py` (`photo` shows how private pictures work)

**How to test.** One way is to move the files to the private storage while the item is hidden. Think about what happens when moving a file fails halfway. Please describe your plan in the issue first.

---

## 12. Run background jobs on hosts without a worker

**Labels:** `help wanted`, `notifications`

**Problem.** Some free hosts cannot keep a second program running. Without it, nobody gets reminders and no account is ever deleted.

**Expected result.** A web address that runs the due jobs, for a scheduler such as GitHub Actions to call. It needs a secret from the settings, works only with POST, stops after about 20 seconds, and does not exist when no secret is set.

**Where to look.** `karayalo/notifications/jobs.py`, `karayalo/notifications/management/commands/run_jobs.py`, `config/urls.py`, `docs/hosting.md`

**How to test.** Test a missing, wrong and right secret. Compare the secret with `constant_time_compare`. Two calls at the same time must not run a job twice.

---

## 13. Offer a lower price for a whole week

**Labels:** `needs discussion`, `listings`

**Problem.** Seven days cost seven times the daily price. Many owners would take less for a longer rental, and now they have to agree on it in messages.

**Expected result.** To be decided here first. One simple version: an optional price for 7 days. A longer rental uses it for each full week.

**Where to look.** `cost` in `karayalo/listings/services.py`, `COPIED` in `karayalo/rentals/services.py`, `rent` in `karayalo/rentals/models.py`

**How to test.** The price is copied to the rental when the request is sent, and that has to include the discount. Whole numbers only.

---

## 14. Show search results on a map

**Labels:** `needs discussion`, `listings`

**Problem.** People want to see what is close to them or on their way. The list shows only a distance.

**Expected result.** To be decided here first: a button that switches between list and map, with one marker for each area of about one kilometre. The list stays the default, because the map needs more data and is harder to use with a keyboard.

**Where to look.** `karayalo/listings/views.py` (`results`), `karayalo/static/js/place.js`, `karayalo/templates/listings/results.html`

**How to test.** Markers must use the rounded place that is stored. Pages without a map must not load the map library.

---

## 15. Load the demo for another city

**Labels:** `good first issue`, `community`

**Problem.** `load_demo` always creates people in Islamabad and prices in rupees. A contributor in another country sees places and prices that mean nothing to them.

**Expected result.** `load_demo --place london` creates the same story with areas, map points, currency and sensible prices for that place. Without the option nothing changes. Adding another place needs only a few lines of data.

**Where to look.** `karayalo/demo/data.py`, `karayalo/demo/load.py`, `karayalo/community/management/commands/load_demo.py`, `tests/test_demo.py`

**How to test.** Load each place into an empty database. Check that every item is within the search radius of the map centre and that a currency without decimals, such as JPY, works.

---

## 16. Show distances in miles where people use miles

**Labels:** `good first issue`, `listings`

**Problem.** Distances are always in kilometres. People in the United States and the United Kingdom think in miles.

**Expected result.** The community settings have a choice between kilometres and miles. Cards, the distance filter and the search radius use it. The database and the calculation stay in kilometres.

**Where to look.** `karayalo/community/models.py`, `karayalo/listings/forms.py` (`SearchForm`), `karayalo/templates/components/card.html`, `tests/test_listings.py`

**How to test.** Test that the filter "Within 5 miles" finds an item at 7 km and not one at 9 km.
