# Sitemap of cornerrenovation.com

`robot.py` runs twice a day in GitHub Actions and writes `sitemap.xml`: every public page of the site, with the date its text last changed. `report.json` holds the last run: when, how many pages, what was added, removed or changed. It also lists `dead_links` (a page of ours that answers 404, and the live pages that still link to it) and `unclosed_tags` (pages where a block of code opens a tag and never closes it). Both lists should be empty. robots.txt of the site points here. cornerrenovation.com/pages.xml leads here too, and cornerrenovation.com/sitemap.xml, a small index file that never needs an update, names it: Bing accepts a list only from the site's own address.

Each page also names its own pictures, for picture search: every photo that stands on the page, but not the menu, the footer, icons, pictures that lead to another page, and pictures that stand on more than 12 pages.
