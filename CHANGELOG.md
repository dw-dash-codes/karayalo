# Changelog

Versions follow [semantic versioning](https://semver.org/). Until version 1.0, a new minor version can change how things work. Read the notes before you update.

## 0.1.0 (not published yet)

The first public version.

### What works

- **Accounts:** sign in with a code by email, profiles, email choices, a list of signed-in devices, data download and account deletion. A community can be open, limited to certain email domains, or approve each person.
- **Items:** up to eight photos, categories with their own questions, price, deposit, a calendar and an approximate place on a map.
- **Search:** by words, category, dates, distance and price, with saved searches that send an email. The home page shows the closest items to people who share a rough location.
- **Rentals:** requests, messages, handover and return with photos that both people confirm, reminders, late returns and problems.
- **Trust:** reviews, reports, blocking, a record of every moderator action, appeals and limits for new accounts.
- **Running it:** Docker setup with HTTPS, a background worker, backups, demo data and guides.

### Known limits

- No real community has used it, and nobody outside the project has reviewed its security.
- The software does not hold or move money.
- The interface is only in English.
- If email stops working, people cannot sign in.
- Automated accessibility checks pass on the main pages. Nobody has tested them with a screen reader yet.
