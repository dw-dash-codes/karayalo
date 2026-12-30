# Security review for version 0.1

Done by the project on 30 December 2026, before the first public version. **It is not an independent audit.** An outside review is still needed before a large community uses this software.

## How it was done

- All code for accounts, items, rentals, moderation, uploads, settings and jobs was read, looking for ways to see, change or keep what a person should not.
- The app was started with real server settings behind a proxy header. Security headers, secure cookies, the redirect to HTTPS, sign-in limits per visitor, unknown host names and forms sent from other sites were checked.
- Dependencies were compared with the public list of known weaknesses, and the workflow files were checked with zizmor.
- Tests cover the wrong person opening each kind of private page, and changes that arrive at the same moment.

## Found and fixed

| Problem | What could happen | Fix |
|---|---|---|
| Changing the email address did not ask for a new code | Someone at an open laptop could move the account to their own address | A fresh code is needed |
| Saving a profile or item wrote every field again | Someone could undo a suspension or a hidden item by saving at the same moment | Only the edited fields are saved |
| Large PNG and WebP photos were opened at full size, eight at a time | A few tiny files could fill the server's memory | A lower limit, and photos shrink as soon as they are read |
| Unfinished items had no limit | One account could fill the disk with photos | At most 20 unfinished items for each person |
| A line break in a name or title stopped emails | Someone could keep emails about a rental from the other person | Line breaks are removed from subjects |
| Old sign-in records, finished jobs and expired blocks were never deleted | Network addresses were kept longer than promised | A daily clean-up |
| Accounts with an unconfirmed address stayed forever | A stranger's address could stay in the database | Deleted after seven days |
| A weak `SECRET_KEY` was accepted on a real server | Someone could forge sign-in cookies | The app refuses to start |
| The private photo folder could be set inside the public one | Private photos could become public | The app refuses to start |
| The build tool was downloaded in its newest version | A bad release could change the site | Fixed version |

Each fix has a test in `tests/test_security.py`, except the last one.

## Main risks and what protects against them

| Risk | Protection |
|---|---|
| Someone takes over an account | One-time codes with few attempts, limits per visitor and address, an email about new devices, sign-out of other devices, a fresh code for the email address, data download and deletion |
| A moderator's account is stolen | Two-factor sign-in, and a record of every action that nobody can edit in the app |
| Seeing someone else's rental or photos | Pages find a rental only through the people in it. Private photos have no public address. |
| Harmful uploads | Only JPEG, PNG and WebP, checked by content, and always saved again as a new file |
| Script injection | All text is escaped, nobody can enter HTML, and a strict Content Security Policy blocks other scripts |
| Forms sent from other sites | Django's token on every form, and cookies that other sites cannot send |
| Finding someone's home | Places are rounded to about one kilometre. Email addresses are never shown to other members. |

## Still open

| What | Why it matters | Plan |
|---|---|---|
| No outside review | The people who wrote the code miss their own mistakes | Ask for one before a public launch |
| Photos of a hidden item still open for someone who saved the exact address | Moderators expect them to be gone | [Issue 13](https://github.com/dw-dash-codes/karayalo/issues/13) |
| An operator with access to the server can read the whole database, including private messages | Members have to trust whoever runs their community | Say so in the privacy page. The template does. |
| Messages between two people have no daily limit | One person can flood another. Blocking and reporting work, and only one email is sent until it is read. | Watch it during the pilot |
| The Tailwind tool is downloaded without comparing its checksum | It runs while the image is built | Compare it once the tool supports this |
| Storage in an S3 service was not tested with a real one | A wrong bucket setting could make photos public | Test before anyone uses it |

### A known weakness that does not affect this project

`GHSA-rr9w-vmjp-9cg9` is in Pillow's `ImageMath`, which can crash on a special TIFF file. This project does not use `ImageMath` and refuses TIFF files. No fixed version of Pillow existed on the day of this review. The automatic check skips this one entry. Remove that exception when a fixed version is out.
