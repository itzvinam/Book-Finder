# 📚 Book Hunter

Search **any book** — popular, obscure, old, out-of-print — on **every
major e-commerce site** and get ready-to-click links.

One command, one pretty card, three shelves of sources:

- 🛒 **Buy in India** — Amazon.in, Flipkart, Bookswagon, Crossword, SapnaOnline
- 🏺 **Rare / used / out-of-print** — AbeBooks, ThriftBooks, eBay
- ℹ️ **Info / library** — Google Books, Goodreads, Open Library,
  Archive.org (old & public-domain scans), WorldCat (libraries worldwide)

## How to use

```bash
cd ~/workspace/agents/book-hunter

# Title + author (best results)
python3 book_hunter.py --title "Verity" --author "Colleen Hoover"

# Just a title
python3 book_hunter.py --title "Metamorphosis" --author "Kafka"

# ISBN — pinpoints one exact edition (hyphens okay)
python3 book_hunter.py --isbn 9781538724736
python3 book_hunter.py 978-1-5387-2473-6        # auto-detected as ISBN

# Short form — title as plain words
python3 book_hunter.py "It Ends With Us"

# Only one site
python3 book_hunter.py --title "Verity" --site abebooks
# sites: amazon | flipkart | bookswagon | crossword | sapna |
#        abebooks | thriftbooks | ebay |
#        googlebooks | goodreads | openlibrary | archive | worldcat | all

# Live mode: book info from Google Books + Open Library APIs,
# plus polite reachability checks on seller pages
python3 book_hunter.py --title "Verity" --author "Colleen Hoover" --live

# Machine-readable output
python3 book_hunter.py --title "Verity" --json

# No arguments = it asks you
python3 book_hunter.py
```

No installs needed — pure Python 3 standard library.

## How "any book" coverage works

- **Three ways in:** `--title`, `--author`, `--isbn`. An ISBN typed as the
  title is auto-detected. ISBNs are checksum-validated; a valid ISBN is
  searched as-is because it fingerprints one exact edition (and Open
  Library gets its direct `/isbn/...` page). An ISBN that fails the
  checksum is flagged and searched as plain text instead.
- **Rare-book shelf:** AbeBooks (used/rare seller network), ThriftBooks
  (used), and eBay (collectible) catch out-of-print titles that Indian
  stores no longer stock. Archive.org may hold a scan of old/public-domain
  books, and WorldCat tells you which libraries worldwide hold a copy —
  if a book exists anywhere, WorldCat usually knows.
- **Fuzzy fallback:** titles with subtitles, leading "The/A/An",
  punctuation, accents, or full author names also get a broader search —
  `"The Metamorphosis: A Novel"` by Franz Kafka → `"Metamorphosis Kafka"` —
  shown under "🔍 Broader search", because sellers often list old/obscure
  books under shorter names.
- **Not-found fallback:** links are *always* produced, network or no
  network. If `--live` finds nothing in the info APIs, it says so plainly
  (that does **not** mean the book doesn't exist) and you still get every
  search link, including the rare/used shelf and WorldCat.

## Example output

```
╭──────────────────────────────────────────────────────────────╮
  📚  BOOK HUNTER — Verity — Colleen Hoover
├──────────────────────────────────────────────────────────────┤
  🛒 Buy in India
    Amazon.in
      https://www.amazon.in/s?k=Verity+Colleen+Hoover&i=stripbooks
    Flipkart
      https://www.flipkart.com/search?q=Verity+Colleen+Hoover
    Bookswagon
      https://www.bookswagon.com/search-books/verity-colleen-hoover
    Crossword
      https://www.crossword.in/search?q=Verity+Colleen+Hoover
    SapnaOnline
      https://www.sapnaonline.com/shop?search=Verity+Colleen+Hoover
  🏺 Rare / used / out-of-print
    AbeBooks (rare & used)
      https://www.abebooks.com/servlet/SearchResults?kn=Verity+Colleen+Hoover
    ThriftBooks (used)
      https://www.thriftbooks.com/browse/?b.search=Verity+Colleen+Hoover
    eBay (used & collectible)
      https://www.ebay.com/sch/i.html?_nkw=Verity+Colleen+Hoover&_sacat=267
  ℹ️  Info / library
    Google Books
      https://books.google.com/books?q=Verity+Colleen+Hoover
    Goodreads
      https://www.goodreads.com/search?q=Verity+Colleen+Hoover
    Open Library
      https://openlibrary.org/search?q=Verity+Colleen+Hoover
    Archive.org (old & public-domain scans)
      https://archive.org/search?query=Verity+Colleen+Hoover
    WorldCat (libraries worldwide)
      https://search.worldcat.org/search?q=Verity+Colleen+Hoover
├──────────────────────────────────────────────────────────────┤
  • Links-only mode (add --live for book info + site checks).
  • Prices/stock live on the site — open a link to see today's real price.
╰──────────────────────────────────────────────────────────────╯
```

## Honest limits (by design)

- **Links, not scraped prices.** Prices and stock change constantly, and
  most big stores block scrapers in their terms. Book Hunter never invents
  a price or claims a book is in stock — the link you open always shows
  the real, current answer.
- **`--live` is polite.** It asks the public Google Books and Open Library
  APIs for book info (title/author/year/pages), checks each seller's
  `robots.txt`, and only where allowed checks that the search page is
  reachable. No login, no captcha solving, no bot-wall bypassing. If a
  site blocks automated checks (many do), it says so plainly and the link
  still works for you.
- **Search links, not product links.** Each link opens that site's search
  results for your title/author/ISBN, so you pick the edition/format
  (paperback, hardcover, Kindle…) yourself.
- Site search URLs can change when a store redesigns. If one stops
  working, fix its template in the `SITES` table at the top of
  `book_hunter.py` — one block per site.

## Add your own site

Open `book_hunter.py`, find the `SITES` table, copy a block:

```python
"mysite": {
    "name": "My Bookstore",
    "kind": "buy",                                  # or "info"
    "group": "buy-india",                           # buy-india | rare-used | info
    "url": "https://example.com/search?q={plus}",   # {plus} {slug} {enc} {isbn}
},
```

- `{plus}` → `verity+colleen+hoover`
- `{slug}` → `verity-colleen-hoover`
- `{enc}` → `verity%20colleen%20hoover`
- `{isbn}` → `9781538724736` (when an ISBN is known)

## Files

- `book_hunter.py` — the whole tool, beginner-commented
- `README.md` — this file
- `.gitignore` — keeps caches out of git
