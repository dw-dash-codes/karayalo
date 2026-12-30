# Run a community

For operators, who own the settings, and moderators, who look after people. [Hosting](hosting.md) covers the server.

## Before anyone joins

- [ ] Set the name, area, time zone, currency and map centre under **Community settings** at `/admin/`.
- [ ] Choose who can join: anyone, only certain email domains, or each person after approval.
- [ ] Check the categories and the list of items that nobody may offer.
- [ ] Add a contact email that someone reads every day.
- [ ] Publish your terms and privacy pages and enter their addresses. Start from the [templates](legal/README.md) and **ask a local lawyer to check them**.
- [ ] Have at least two moderators.
- [ ] Do one complete rental yourself, from request to return.
- [ ] Clear **Notice on every page** in the community settings. While it is there, every page says that the site is being tested, and search engines stay away.

Start with people who know each other, and with one or two kinds of items. Ten party dresses in one place are more useful than one item in each of ten categories.

## Moderators

Ask the person to join like everyone else. In the admin site, open **People**, choose them and tick **moderator or operator**. They then set up two-factor sign-in and find their work at `/moderation/`.

**Why two?** Nobody sees a case they are part of. With one moderator, nobody can handle a report about that person.

Only operators can open the settings, change someone's role or suspend a moderator.

### What waits at /moderation/

| List | What to do |
|---|---|
| Reports and appeals | Read it, then hide the content, warn, suspend, ban, or take no action |
| Rentals that need a decision | Look at the photos and the history, then record what happened |
| Waiting to join | Approve people, if your community checks each one |

Moderators get an email for each new case.

### Decide a report

1. Read what was reported. The report keeps the text as it was, even if the person changed it later.
2. Open the person's page to see earlier warnings.
3. Choose the mildest step that solves the problem, and write a reason. **The person reads this reason, so never say who reported them.**

| Step | Good for |
|---|---|
| Hide the content | One bad photo, message or item |
| Warn | A first mistake |
| Suspend for 7 or 30 days | Something serious, or a second time |
| Ban | Fraud, threats, stolen items |

A suspension hides the person's items, ends their open requests and cancels rentals that have not started. Someone who has an item on loan can still sign in and return it. They can appeal once. Let another moderator decide the appeal if you can.

### Settle a dispute

Compare the handover photos with the return photos. Read both sides in the conversation. You can read private messages only when someone reported a problem, and both people see that you did.

You cannot move money. Write down what you found and what you think is fair, such as "The wheel broke during the rental. Keep 500 of the deposit." If someone refuses, you can suspend them.

**In danger or with a crime, tell people to contact the police.** Keep the case open so that the evidence stays, and do not promise an outcome.

## Limits for new accounts

For the first 14 days, an account can list 10 items and send 5 requests in 24 hours. Change this in the community settings. Lower numbers stop spam, and higher numbers help when you collect the first items.

## When someone leaves

People download their data and delete their account themselves. Deletion happens seven days later. It waits for unfinished rentals, for the week in which a problem can be reported, and up to 30 days for open reports.

If you need to do something by hand for a privacy request, the [specification](SPEC.md#how-long-data-is-kept) lists what is kept and for how long.

## Is everything working?

Once a week, open the admin site and look at **Jobs**.

- **Failed** jobs were tried five times. The error is on the job's page. A failed `delete_account` needs your attention first.
- Many **waiting** jobs with a time in the past mean that the worker is not running. On the server, check `docker compose ps`.
