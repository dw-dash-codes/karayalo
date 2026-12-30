# Karaya Lo: product and technical specification

| | |
|---|---|
| Status | Approved for version 1 on 29 December 2026. The founder delegated decisions D1 to D5. |
| Date | 29 December 2026 |
| Founder | Danish Waheed |
| Name | Karaya Lo, Urdu for "rent it" (see section 16) |
| License | AGPL-3.0-or-later |

## 1. Summary

Karaya Lo is open-source software that lets people in one community rent useful things from each other. A person lists something they rarely use, such as a suit, a speaker or a barbecue grill. Someone nearby rents it for a few days, collects it, and brings it back.

Any city, neighbourhood or university can run its own copy. The founder runs the first one in Islamabad and Rawalpindi.

### The problem

- People own useful things that sit unused for most of the year.
- Other people nearby need those things for a day or two, and shops are expensive or have little choice.
- Lending to a stranger feels risky. There is no record of the item's condition, the deposit or the person's history.

Listing sites already help strangers find each other. Karaya Lo's job is the third point: making a rental between strangers feel safe and clear.

### What already exists

| Project | What it is | What we learn |
|---|---|---|
| [Rent It](https://www.brandsynario.com/media-advertising/rent-it-is-giving-wedding-wear-a-second-life/) (Lahore) | Managed rental of designer wedding wear. Reports 106% yearly revenue growth. | Demand for event clothing exists in Pakistan |
| [Kiraye Per](https://gust.com/companies/kirayeper) (Lahore, 2020) | Community rental of unused items. Current status unknown. | The general idea has been tried locally. Find out what happened. |
| [Sharetribe Go](https://github.com/sharetribe/sharetribe) | Marketplace software. No longer maintained, and [no longer open source](https://sharetribe.com/balanced/sharetribe-go-becomes-source-available). | There is room for a maintained open-source option |

A [2015 analysis of rental marketplaces](https://techcrunch.com/2015/09/24/the-problem-with-rental-marketplaces/) names two common causes of failure: low order values and people renting too rarely. That shapes the launch plan in section 3.

## 2. Principles

These settle arguments when a decision is unclear.

1. **Trust before growth.** If a feature brings users but makes a rental less safe, leave it out.
2. **Simple enough for anyone.** A first-time user should be able to list or request an item without help.
3. **The software never holds money.** Not in version 1.
4. **Collect as little personal data as possible.** Data we do not store cannot leak.
5. **Honest wording.** A badge says exactly what was checked. No fake urgency, hidden costs or invented reviews.
6. **Easy to run.** One person with one small server can operate a community.

## 3. Launch plan and scope

The software supports every category. The first community starts narrow, because a site with ten items in each of twenty categories looks empty.

**First community:** Islamabad and Rawalpindi, starting with one university or a group of people who know each other.
**First categories:** event clothing, shoes and accessories. Then party and event equipment.

### In version 1

- Accounts with confirmed email
- Listings with photos, price, deposit and availability
- Search by words, category, dates and distance
- Rental requests, approval and messages
- Handover and return records with photos
- Reviews, reports, blocking and moderation
- Settings that adapt one copy to one community

### Not in version 1

| Left out | Reason |
|---|---|
| Online payments and commission | Rules on holding other people's money must be confirmed first. The founder also wants trust before income. |
| Platform-held deposits | Same reason. The borrower gives the refundable deposit to the owner at handover, and the owner gives it back at return. The app records both steps. |
| Government ID upload | Storing ID images creates a serious leak risk, and we have no reliable way to verify them |
| AI deposit suggestions | Needs data from real rentals |
| Native mobile apps | The website works on phones. Build an app when people return often enough to want one. |
| Delivery and insurance | Need local partners |
| Several communities in one copy | Adds complexity to every permission check |
| Food and other consumables | They cannot be returned. Cooking and serving equipment is fine. |
| Vehicles, rooms and property | Different laws and risks |

## 4. People

| Role | What they need |
|---|---|
| **Visitor** | Browse without an account |
| **Borrower** | Find an item for certain dates, know the full cost, and trust the owner |
| **Owner** | List quickly, choose who borrows, and have proof if something is damaged |
| **Moderator** | See reports and act on them quickly |
| **Operator** | Install, configure, back up and update a community's copy |
| **Contributor** | Get the project running quickly and find a suitable task |

One account can both own and borrow. There is no separate signup.

## 5. Main journeys

### List an item
1. Choose **List an item** and add photos.
2. Enter a title, category, condition and short description. Clothing also asks for size.
3. Set the daily price and deposit. The app shows an example: "3 days: Rs 3,000 rent + Rs 5,000 refundable deposit".
4. Pick an approximate area, then publish.

Target: under three minutes on a phone with photos ready.

### Rent an item
1. Search, optionally with dates and distance.
2. Open an item. See photos, total cost, deposit, owner's history and rules.
3. Choose dates and send a request with a short message.
4. The owner approves or declines. Approval reserves the dates and reveals the pickup details to the borrower.
5. They meet. The owner records the item's condition with photos, and the borrower confirms. Rent and deposit are paid directly.
6. The item comes back. The borrower records the return, and the owner confirms the condition and that the deposit was returned.
7. Each reviews the other.

### Something goes wrong
1. Either person selects **Report a problem** and describes it.
2. The rental is marked as disputed, and its photos are kept.
3. A moderator sees both sides, the photos and the messages, and records an outcome.
4. The moderator may warn or suspend an account. The app cannot recover money, and says so clearly before anyone rents.

### Who holds the money

The deposit is always the borrower's money. It goes back in full when the item comes back in the agreed condition.

| | Version 1 | Planned later |
|---|---|---|
| Rent | Paid directly to the owner | Paid in the app |
| Deposit during the rental | Held by the owner | Held by a licensed payment partner |
| Deposit after a good return | Owner hands it back, and both confirm | Released to the borrower when the owner approves the return |
| Damage | The two people agree, with photos as evidence | The agreed amount goes to the owner and the rest to the borrower |
| Commission | None | A percentage of the rent only, never of the deposit |

**Known weakness of version 1:** if an owner refuses to return a deposit, moderators can suspend the account but cannot recover the money. The app must say this before a request is sent.

**Before the later model is built:** a payment partner and a lawyer must confirm that it is allowed. The founder must never hold deposits in a personal account. The design must also stop an owner from delaying a refund by not responding.

## 6. Functional requirements

Each requirement has an ID so that tests and issues can refer to it.

### Accounts
- **A1.** Sign in with an email address and a one-time code. No password is required.
- **A2.** Email must be confirmed before listing, requesting or messaging.
- **A3.** A profile shows display name, photo, area, join month, badges, completed rentals and reviews. It never shows email or phone number.
- **A4.** Users confirm that they are 18 or older.
- **A5.** Users can download their data and delete their account. Both ask for a fresh sign-in code first.
  - The download is a ZIP file with everything the person wrote or uploaded, and the reviews and moderator decisions they can already see. It leaves out unpublished reviews about them and says nothing about who reported them.
  - Asking for deletion hides the profile and items at once and ends open requests. The account is deleted after seven days, and the person can change their mind until then.
  - Deletion waits for unfinished rentals, for the seven days in which a problem can be reported, and for open reports about the person. Reports can delay it for 30 days at most.
  - Items, photos, messages, saved searches, blocks, sign-in records and reviews about the person are deleted. Rentals, the reviews they wrote and their reports stay under "Former member".
  - Moderators and operators give up that role before they can delete their account.
- **A6.** The operator chooses open signup, approval by a moderator, or signup limited to certain email domains. Moderators hear about each new person who waits, and approving is recorded like every other action.

### Listings
- **L1.** Requires 1 to 8 photos, title, category, condition, description, daily price, deposit, replacement value and area.
- **L2.** A daily price of zero is allowed and shown as "Free to borrow".
- **L3.** The deposit cannot exceed the replacement value stated by the owner. The form starts at 20% of that value. This number is a starting guess to review after the pilot.
- **L4.** Categories can ask extra questions, such as size for clothing. Operators can edit categories.
- **L5.** Owners can set a minimum and maximum rental length, and days needed between rentals for cleaning.
- **L6.** Owners can block dates, pause a listing or delete it. A listing with an approved or active rental cannot be deleted.
- **L7.** One listing is one physical item.
- **L8.** The default list of banned items covers weapons, illegal goods, drugs and medicine, alcohol, identity documents, live animals, underwear, and safety gear whose history matters, such as helmets and child car seats.

### Search
- **S1.** Filter by words, category, available dates, distance and maximum daily price.
- **S2.** Choosing dates removes items that are not available for all of them.
- **S3.** Results show the photo, title, daily price, deposit, approximate distance and owner rating.
- **S4.** When nothing matches, suggest wider dates or distance and offer to save the search. Saved searches send an email when a match is listed.

### Rentals
- **R1.** A request holds a start date, an end date and a message. Sending it does not reserve the dates.
- **R2.** Approval reserves the dates. Two approved rentals can never overlap, even if approved at the same moment.
- **R3.** An unanswered request expires after 48 hours, or at the end of the first day if sooner.
- **R4.** Price, deposit and rules are copied to the rental when the request is sent. Later edits to the listing do not change it.
- **R5.** Handover and return each need both people to confirm. Either person can record a step, and photos are required from the person who does. Each says separately whether the money changed hands. A record made by mistake can be removed until it is confirmed or questioned.
- **R6.** If the other person does not confirm within 24 hours, send a reminder and show the step as "confirmed by one person". Never confirm on someone's behalf. Once the borrower has recorded a return, overdue reminders stop. If a step is still unconfirmed after seven days, a moderator reviews the evidence and either completes the step or opens a dispute.
- **R7.** A rental that passes its end date without a return is shown as overdue to both people, with daily reminders for up to seven days. A moderator is notified on day two.
- **R8.** Both people can cancel before handover and must give a reason. A cancellation is late from the day before the first day. Two or more in a year appear on the profile. Once a handover is recorded, the rental can no longer be cancelled by either person.
- **R9.** If no handover is recorded by the end of the day after the start date, ask both people what happened. Either can then cancel with the reason "did not take place", which releases the dates.
- **R10.** If an overdue item is already reserved by someone else, warn the owner and the next borrower as soon as the next rental is three days away or less. Until the item is back, its calendar stays closed. The next borrower can cancel without it counting against them.

### Messages and notifications
- **M1.** Each request has one private conversation between the two people. Moderators can read it only when someone reported a problem with that rental or a message in it, and each access is logged. For a problem, both people see the access in the rental's history. For a reported message it goes in the audit log only, because the history would tell the reported person who reported them.
- **M2.** Emails cover new requests, approvals, declines, messages, reminders, overdue items and reviews. Users can turn off all but the essential ones.
- **M3.** The conversation shows a short safety note: meet in a public place, check the item, and pay only at handover.

### Trust and moderation
- **T1.** Badges state facts: "Email confirmed", or "Example University member" where the operator checked the email domain. Never "Trusted" or "Safe".
- **T2.** Only people who completed a rental together can review each other, with one to five and optional words. They have 14 days from the return, or from a moderator's decision. Reviews appear when both are submitted, or when the 14 days are over. Nobody can write or change a review after seeing the other one. A dispute holds back reviews that are not published yet.
- **T3.** Listings, profiles, messages and reviews can be reported. The report keeps a copy of the text, so a later edit does not remove the evidence. Only the person who received a message can report it. The reported person is never told who reported them.
- **T4.** Blocking someone stops all contact and hides each person's listings from the other. Open requests between them end. An active rental stays open until it is returned, and the two can write to each other until then. The blocked person is not told.
- **T5.** Moderators can hide content, warn, suspend or ban. Every action records who, when and why.
  - Nobody moderates a case they are part of. Only an operator can suspend another moderator, and operators cannot be suspended in the app.
  - A suspension cancels approved rentals that have not started and ends open requests. It never counts as the other person's cancellation. If an item is already on loan, both people can still finish that rental.
  - Someone who deletes their account while suspended cannot join again with the same address until the suspension ends. Only a keyed hash of the address is kept.
- **T6.** Suspended users see the reason and the end date, and can write one appeal for each suspension. Moderators see it in the same list as reports.
- **T7.** Accounts in their first 14 days can publish 10 new listings and send 5 requests in 24 hours. The operator can change these numbers. Everyone can send 10 reports in 24 hours. Moderators have no limits.

### Operator settings
- **O1.** Community name, country, currency, time zone, map centre and search radius. A logo and a colour are planned and not built yet.
- **O2.** Categories, banned items, signup mode, limits for new accounts, contact address, and links to terms and privacy pages.

## 7. Rental states

```text
                 +--> DECLINED
                 +--> WITHDRAWN
                 +--> EXPIRED
                 |
REQUESTED -------+--> APPROVED ---+--> CANCELLED
                                  |
                                  +--> HANDED_OVER ---+--> RETURNED
                                                      |       |
                                                      |       v (within 7 days)
                                                      +--> DISPUTED --> RESOLVED
```

| Change | Who can make it | Effect |
|---|---|---|
| Requested to approved | Owner | Dates are reserved. Overlapping requests are declined with a clear reason. |
| Requested to declined | Owner | Borrower is told |
| Requested to withdrawn | Borrower | Owner is told |
| Requested to expired | System | Both are told |
| Approved to cancelled | Either, or a moderator | Dates are released |
| Approved to handed over | Both confirm, or a moderator under R6 | Rental is active |
| Handed over to returned | Both confirm, or a moderator under R6 | Reviews open |
| Handed over to disputed | Either, or a moderator under R6 | Moderator is told and photos are kept |
| Returned to disputed | Either, within seven days | Same as above |
| Disputed to resolved | Moderator | Outcome is recorded and reviews open |

"Overdue" is worked out from the dates and is not a stored state. No other changes are allowed, and code must enforce this in one place.

## 8. Technology

### Decision

**Python and Django, with PostgreSQL.** Pages are rendered on the server, with HTMX for small updates and very little custom JavaScript.

### Options compared

The founder asked for the best fit for the project, not for his existing skills.

| Need | Django | Next.js (TypeScript) | Supabase plus a JavaScript frontend |
|---|---|---|---|
| Admin and moderation tools | Included | Build or add | Partly included |
| Accounts, permissions, forms, migrations | Included or mature add-ons | Assemble from several libraries | Included, with rules written in SQL |
| Translation and right-to-left languages | [Included](https://docs.djangoproject.com/en/stable/topics/i18n/translation/) | Through add-ons | Through add-ons |
| Preventing double booking | [Built-in support](https://docs.djangoproject.com/en/stable/ref/contrib/postgres/constraints/) | Hand-written SQL | Hand-written SQL |
| Running your own copy | One app and one database | One app and one database | Many services |
| Long-term support releases | Yes | Shorter cycle | Depends on frontend |
| Number of possible contributors | Large | Largest | Large |
| Rich interactions | Good enough for this product | Best | Best |

### Why not Next.js

Next.js would attract more contributors, and that is a real cost of this decision. Security decided it. Volunteers will run this software, hold their neighbours' data, and sometimes update late.

- Next.js published three critical remote-code-execution fixes in autumn 2026: one [on 22 September](https://nextjs.org/blog/nextjs-security-update-september-22-2026) and two [on 14 October](https://nextjs.org/blog/nextjs-security-update-october-14-2026).
- Django is not free of problems. It [disclosed 45 issues](https://docs.djangoproject.com/en/stable/releases/security/) between February and December 2026, including four SQL injection issues. One could lead to remote code execution through its raster map features. Karaya Lo will not use Django's map module (GeoDjango), which removes that issue and several others.

Neither choice removes the need to update quickly. Section 11 covers that.

### Components

| Part | Choice | Reason |
|---|---|---|
| Framework | Django 6.1, then 6.2 LTS | [6.2 LTS is due in April 2027](https://www.djangoproject.com/download/), with support until April 2030 |
| Language | Python 3.12 or newer, managed with `uv` | Required by Django 6.1 |
| Database | PostgreSQL | Date ranges and exclusion constraints prevent double booking |
| Accounts | django-allauth | Email codes, rate limits, two-factor sign-in and passkeys |
| Pages | HTML from the server, with a few small scripts | Keeps logic on the server. HTMX was planned and was not needed. |
| Styling | Tailwind CSS, standalone build | Contributors do not need Node.js |
| Maps | MapLibre with [OpenFreeMap](https://openfreemap.org/) | Free, no key, commercial use allowed |
| Photo storage | Local disk or any S3-compatible service | Operator's choice |
| Email | SMTP or a provider's API through django-anymail | Some free hosts block SMTP |
| Tests | pytest and Playwright | Fast rule tests and real browser tests |
| Code checks | Ruff | One tool for style and linting |

**Later:** a mobile app would need an API. The rules in section 9 live outside the page code so that an API can reuse them.

## 9. Architecture

```text
Browser (phone or computer)
        |
     HTTPS
        |
  Django application
   |- pages and forms       what people see
   |- services              all rules: request, approve, hand over, return
   |- models                data and database constraints
   |- admin                 moderators and operators
        |                |                 |
   PostgreSQL      Photo storage     Email provider
        |
  Job runner (same code): reminders, expiry, email, photo clean-up
```

### Code areas

| App | Responsibility |
|---|---|
| `accounts` | Profiles, badges, blocking, data export and deletion |
| `listings` | Items, photos, categories and search |
| `rentals` | Requests, state changes, condition records and conversations |
| `trust` | Reviews, reports, moderation and audit log |
| `community` | Operator settings |
| `notifications` | Email content, preferences and the job queue |

Pages call services, and services change data. No page or admin action may change a rental's state directly.

### Main data

| Record | Key fields |
|---|---|
| User | email, display name, area, joined, suspended until, reason, deletion asked |
| Block | blocker, blocked |
| Listing | owner, category, title, condition, daily price, deposit, replacement value, approximate location, status |
| ListingPhoto | listing, file, order, description |
| Rental | listing, owner, borrower, dates, state, copied price, deposit and rules |
| CalendarHold | listing, date range, kind (rental or owner block) |
| ConditionRecord | rental, stage (handover or return), recorded by, confirmed by, photos, notes |
| Message | rental, sender, text, time |
| Review | rental, author, subject, rating, text, visible from, hidden |
| Report | reporter, person, target, copy of the text, reason, status, outcome |
| RentalEvent | rental, kind, actor, text, time |
| AuditEntry | actor, action, person, target, reason, time |
| Job | kind, payload, run at, attempts, status |

### Important design rules

- **Double booking.** Rentals and owner-blocked dates share the `CalendarHold` table. A database exclusion constraint rejects overlapping holds for the same listing. It compares the listing as a one-value number range, so PostgreSQL needs no extension. This was tested on 29 December 2026. Cleaning days are added to the end of a rental's hold. Checking in code alone is not enough, because two approvals can happen at once.
- **Money.** Store whole numbers in the currency's smallest unit, with the currency code. Never use floating-point numbers.
- **Location.** Round coordinates to two decimal places, about one kilometre, before saving. The exact meeting place is typed by the owner and shown only after approval.
- **Distance.** Use a simple bounding box and distance formula. A city-sized community does not need a map database extension.
- **Address search.** Do not use OpenStreetMap's public Nominatim server for suggestions while typing. [Its policy forbids that](https://operations.osmfoundation.org/policies/nominatim/). People pick a point on the map or type an area name.
- **Jobs.** Jobs are saved in the database in the same transaction as the change that caused them, and are safe to run twice.
- **Dates.** Rentals use whole days in the community's time zone.

## 10. Design and usability

The founder chose this look on 30 December 2026: a clean marketplace with real photos, a white background, warm neutrals and one burnt-orange colour for actions. An earlier version with drawn people was dropped, because it looked like a cartoon and did not feel trustworthy.

- **The first screen speaks to owners.** "Got extra? Rent it out." comes first, because a community without items has nothing to offer borrowers. Finding something is the second button and a link that is always in reach.
- **The home page answers one question at a time:** what is this, what can I find, what is there now, what could I earn, how does it work, can I trust it, what do I do next.
- **Photos do the work.** Items are photos on white. Frames, shadows and colour stay quiet.
- **Orange means "do this".** It is used for the main action and for the current page.
- **On phones the main links sit at the bottom**, where the thumb is. "Rent out" stands in the middle.
- **Rubik for headings, Figtree for reading.** Rubik also has Arabic, Cyrillic and Hebrew letters, which helps later translations.
- **Nobody is presented as a member who is not one.** The photos show things and hands, not smiling "customers". Reviews on the home page are real ones or none.
- **Earnings are never promised.** The calculator multiplies the person's own price by their own days, and says so.

These rules apply to every page:

- **Phone first.** Design at 360 pixels wide, then expand.
- **One main action per screen**, in plain words such as "Send request".
- **Show the full cost early.** Rent, deposit and total appear before the request button.
- **Put trust information where the decision is made.** Rating, completed rentals and badges sit beside the request button.
- **Always answer "what happens next?"** Every rental page shows the current step, who must act, and the deadline.
- **Good defaults.** Remember the user's area and suggest a deposit.
- **Prevent mistakes.** Unavailable dates cannot be selected. Serious actions explain their effect first.
- **Never manipulate.** No countdowns, "3 people are viewing this", or pre-ticked options.
- **Accessibility.** Meet WCAG 2.2 AA: keyboard use, visible focus, 4.5:1 text contrast, 44-pixel touch targets, and no meaning shown by colour alone.
- **Speed.** On a mid-range phone with a slow 4G connection, the main content appears within 2.5 seconds. Pages without a map load less than 100 KB of JavaScript.

### Language

All code, documentation, issues and interface text are in English. Interface text goes through Django's translation system from the first commit, so volunteers can add languages, including right-to-left ones, without changing code.

## 11. Security and privacy

| Risk | Protection |
|---|---|
| Account takeover | One-time codes, rate limits, sign-out of all devices, email on new sign-in, and a fresh code before changing the email address |
| Moderator account stolen | Two-factor sign-in required for moderators and operators, including the admin site |
| Seeing someone else's rental or photos | Every query is limited to the people involved. Tests cover each private page with the wrong user. |
| Harmful uploads | Accept JPEG, PNG and WebP only. Check the real type, limit size, and re-encode every image. Limit unfinished items to 20 for each person. |
| Location hidden in photos | Re-encoding removes all metadata |
| Condition photos leaking | Private storage. Photos have no public address, and a page checks who is asking every time. |
| Script injection | Escaped output, no user HTML, and a strict Content Security Policy |
| Scams and spam | Limits for new accounts, reports, and warnings about paying before meeting |
| Stalking or harassment | Approximate area only, blocking, no public contact details |
| Outdated copies | Automated dependency updates and security releases. A notice in the admin site is planned. |
| Leaked secrets | Environment variables only, secret scanning, and no real data in the repository |

When the update notice is built, it will only read the public release list and send no information about the community.

### How long data is kept

| Data | Kept for |
|---|---|
| Condition photos | 90 days after the rental closes, or 90 days after a dispute is resolved |
| Messages | 12 months after the rental closes, or after a dispute is resolved if later |
| Declined or expired requests | 6 months |
| Reports and audit log | 24 months after the report is closed or the action is taken |
| Address of a suspended person who left | A keyed hash, until the suspension ends |
| Someone who joined and never confirmed the address | 7 days |
| Network address and browser of a signed-in device | Until that sign-in ends |
| Finished background jobs | 30 days |
| Deleted account | Personal details removed after 7 days. Unfinished rentals and disputes delay this until they end, and open reports for up to 30 days. |

These are proposals. Each operator is responsible for the privacy law where they run the software. The project supplies template terms and privacy pages, which **a local lawyer should review** before a public launch.

### Reporting a vulnerability

Security problems go through GitHub's private vulnerability reporting, never a public issue. `SECURITY.md` explains how.

## 12. Hosting

### For any community
`docker compose up` starts the app, database, job runner and web server. The guide covers a domain, HTTPS, email, daily backups, restoring a backup and updating.

### For the pilot, at close to no cost

| Need | Service | Free limit that matters |
|---|---|---|
| App | [Render](https://render.com/docs/free) | Sleeps after 15 quiet minutes and takes about a minute to wake. Blocks SMTP. |
| Database | [Neon](https://neon.com/pricing) | 1 GB per project |
| Photos | [Cloudflare R2](https://developers.cloudflare.com/r2/pricing/) | 10 GB |
| Email | [Resend](https://resend.com/pricing) | 100 emails a day |
| Code, tests, issues | GitHub | Free for public repositories |

- **A domain name is the one likely cost.** It is probably needed to send email to real users. Confirm this and the price before buying.
- **The one-minute wake-up will put people off.** It is acceptable for a pilot with people we know. Move to a small paid server before the public launch.
- **Vercel's free plan is ruled out.** [Its terms](https://vercel.com/legal/terms) allow only personal or non-commercial use, and this may earn money later.
- Free hosts do not include a job runner. A scheduled GitHub Action would call a protected address that runs due jobs. This is not built yet and has to come before the pilot if a free host is used.

## 13. Quality

- Every requirement in section 6 has at least one test that names its ID.
- Every allowed state change in section 7 is tested, and so is every forbidden one.
- A test approves two overlapping requests at the same time and confirms that only one succeeds.
- Browser tests cover listing an item, a full rental between two users, a dispute, and blocking.
- Automated accessibility checks run on every main page, followed by a manual keyboard and screen-reader check before each release.
- Tests, linting, dependency checks and secret scanning must pass before a merge.
- A backup is restored on a clean machine before the pilot begins.

## 14. Open-source plan

### Publish early
Publish the repository once a complete rental works from start to finish. Finishing everything first would leave contributors nothing meaningful to do and delay useful feedback.

### License
**AGPL-3.0-or-later.** Anyone may use, change and sell the software. Someone who [changes it and runs it for others](https://choosealicense.com/licenses/agpl-3.0/) must offer their users the changed source code. MIT is simpler and some companies prefer it, but it would allow a closed copy.

The founder can still earn from a hosted service, support, or fees in their own community. The license covers code and not the name, so `GOVERNANCE.md` says who may use "Karaya Lo".

Contributors keep their copyright and sign off commits with a Developer Certificate of Origin. **Consequence:** the project could not later be relicensed without every contributor's agreement.

### Files needed at publication
`README.md`, `LICENSE`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `GOVERNANCE.md`, `CHANGELOG.md`, issue and pull-request templates, an architecture guide, demo data and screenshots.

### Welcoming contributors
- A new contributor can run the project with demo data in under 15 minutes.
- Issues state the problem, expected result, relevant files and how to test.
- Labels: `good first issue`, `help wanted`, `needs design`, `needs discussion`, plus one for each code area.
- Reply to every new issue and pull request within three days.
- The founder makes final decisions at first. `GOVERNANCE.md` explains how regular contributors become maintainers.
- Maintainers review all changes to sign-in, permissions, rental states and personal data with extra care.

### First public issues
Only real work that is still open. The first 16 are [on GitHub](https://github.com/dw-dash-codes/karayalo/issues): small ones for a first contribution, medium ones that need help, and two that need a discussion first.

Ideas for later: import listings from a spreadsheet, browser notifications, size guides by region, deployment guides for more hosts, deposit suggestions based on completed rentals, a public API, and a payment provider after legal review.

## 15. Build plan

Each milestone must meet its exit test before the next begins.

| Milestone | Work | Exit test |
|---|---|---|
| **0. Check demand** | Ask 20 people what they would rent out or borrow. Arrange 3 to 5 real rentals by WhatsApp. Find out what happened to Kiraye Per. | At least 3 completed rentals and a written summary. Can run alongside milestones 1 and 2. |
| **1. Foundation** | Project setup, automated checks, accounts, community settings, visual design | A person can sign in by email code on a deployed test site |
| **2. Listings** | Items, photos, categories, availability, search | An item can be listed on a phone in under 3 minutes and found by date and distance |
| **3. Rentals** | Requests, calendar, messages, handover, return, jobs, email | Two people complete a rental in the app, and the double-booking test passes |
| **4. Trust** | Reviews, reports, blocking, moderation, data export and deletion | A moderator resolves a test dispute, and the wrong-user tests pass |
| **5. Public release (v0.1)** | Security review, guides, demo data, project files, first issues | Someone outside the project installs it using only the guide |
| **6. Pilot** | Run in the first community | The targets below are met |
| **7. Launch** | Paid server, website, LinkedIn, Reddit, Product Hunt, short videos | Real results from the pilot are used in every announcement |

### Pilot targets

These are proposals for the first eight weeks.

| Measure | Target |
|---|---|
| Listings | 50, from at least 20 owners |
| Completed rentals | 10 |
| Requests answered within 24 hours | 70% |
| People who rent or lend a second time | 3 |
| Rentals ending in a dispute | Fewer than 1 in 10 |
| Reports handled within 48 hours | All |

If fewer than three rentals are completed, stop adding features and talk to users.

## 16. Risks and open decisions

### Main risks

| Risk | Response |
|---|---|
| Not enough items or borrowers | Launch in one group and one category, and list the first items personally |
| People arrange the next rental privately | Accept it at first. Records, reviews and reminders are the reason to return. |
| Damage or theft | Deposit, photos, reviews and clear wording that the platform does not insure items |
| Safety when meeting | Public meeting places, blocking, reporting and quick moderation |
| Founder overload | Small scope, automated checks, and shared moderation |
| Copies left without updates | Simple updates and visible security notices |

### Decisions made

| # | Decision | Choice |
|---|---|---|
| D1 | Name | **Karaya Lo**, chosen by the founder on 30 December 2026. It replaces the working name Borrowfolk. It is Urdu for "rent it", and all other text stays in English. On that day `karayalo` was free as .com, .org and .app, on GitHub and on PyPI. A company in Lahore uses the similar name Kiraye Per. This is not a trademark check. |
| D2 | Stack | Django and PostgreSQL |
| D3 | License | AGPL-3.0-or-later |
| D4 | First community | One university, then the wider twin cities |
| D5 | First categories | Event clothing, shoes and accessories |

### Still to confirm

| Question | Needed before |
|---|---|
| Is "Karaya Lo" free of trademark conflicts? | Publishing |
| Do Render, Resend and Cloudflare require a payment card or domain? | Milestone 1 deployment |
| What does Pakistani law require for holding deposits, taking commission and storing personal data? | Any payment feature. Privacy part before the public launch. |
| Does the university allow this activity and the use of its name? | Pilot |
