#!/usr/bin/env python3
"""
📚 Book Hunter — find ANY book on e-commerce sites, get the links.

Popular, obscure, old, out-of-print — give it a title, an author, or an
ISBN, and it builds a ready-to-click search link for each seller/source,
so you can compare editions and prices yourself in one tap each.

How "any book" coverage works:
  * Three ways in: --title, --author, --isbn (an ISBN typed as the title
    is auto-detected too). ISBNs are checksum-validated; a valid ISBN is
    searched as-is, because it pinpoints one exact edition.
  * Three shelves of sources:
      🛒 Buy in India — Amazon.in, Flipkart, Bookswagon, Crossword, SapnaOnline
      🏺 Rare / used / out-of-print — AbeBooks, ThriftBooks, eBay
      ℹ️  Info / library — Google Books, Goodreads, Open Library,
          Archive.org, WorldCat (libraries worldwide — if a book exists
          anywhere, WorldCat usually knows; Archive.org may have a scan
          of old/public-domain books)
  * Fuzzy fallback: if your title has a subtitle, a leading "The/A/An",
    punctuation, or a full author name, Book Hunter also builds a broader
    search ("The Metamorphosis: A Novel" by Franz Kafka -> "Metamorphosis
    Kafka") and shows those links under "broader search", because sellers
    often list old/obscure books under shorter names.
  * Not-found fallback: links are ALWAYS produced, network or no network.
    If --live finds nothing, it says so plainly — that does not mean the
    book doesn't exist — and you still get every search link.

Honest design (read this!):
  * By DEFAULT it only builds links. It does not scrape prices, because
    prices/stock change constantly and most big stores block scrapers.
    A link you open yourself always shows the real, current price.
  * With --live it *tries* polite things: the public Google Books and
    Open Library APIs for book info, and robots.txt-respecting
    reachability checks on seller pages (status only — no price scraping,
    no login, no bypassing bot walls).
  * It NEVER invents a price, availability, or a "found it!" it didn't see.

Examples:
    python3 book_hunter.py --title "Verity" --author "Colleen Hoover"
    python3 book_hunter.py --title "Metamorphosis" --author "Kafka"
    python3 book_hunter.py --isbn 9781538724736
    python3 book_hunter.py 978-1-5387-2473-6
    python3 book_hunter.py "It Ends With Us" --site amazon
    python3 book_hunter.py --title "Verity" --live
    python3 book_hunter.py --title "Verity" --json
"""

import argparse
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

# ---------------------------------------------------------------------------
# The sources Book Hunter knows about, grouped into three shelves.
# Each entry: display name, kind ("buy" or "info"), group, URL template.
# Templates use placeholders filled in build_links():
#   {plus}  -> "verity+colleen+hoover"     (spaces become +)
#   {slug}  -> "verity-colleen-hoover"     (spaces become -, Bookswagon style)
#   {enc}   -> "verity%20colleen%20hoover" (percent-encoded)
#   {isbn}  -> "9781538724736"             (only when an ISBN is known)
# To add a site: copy a block, change name + template. That's it.
# ---------------------------------------------------------------------------
SITES = {
    # --- 🛒 Buy in India ---------------------------------------------------
    "amazon": {
        "name": "Amazon.in",
        "kind": "buy",
        "group": "buy-india",
        # i=stripbooks limits Amazon search to the Books department.
        "url": "https://www.amazon.in/s?k={plus}&i=stripbooks",
    },
    "flipkart": {
        "name": "Flipkart",
        "kind": "buy",
        "group": "buy-india",
        "url": "https://www.flipkart.com/search?q={plus}",
    },
    "bookswagon": {
        "name": "Bookswagon",
        "kind": "buy",
        "group": "buy-india",
        # Bookswagon puts the search words in the path, joined by hyphens,
        # e.g. https://www.bookswagon.com/search-books/metamorphosis
        "url": "https://www.bookswagon.com/search-books/{slug}",
    },
    "crossword": {
        "name": "Crossword",
        "kind": "buy",
        "group": "buy-india",
        # Crossword runs on Shopify; /search?q= is Shopify's search page.
        "url": "https://www.crossword.in/search?q={plus}",
    },
    "sapna": {
        "name": "SapnaOnline",
        "kind": "buy",
        "group": "buy-india",
        "url": "https://www.sapnaonline.com/shop?search={plus}",
    },
    # --- 🏺 Rare / used / out-of-print --------------------------------------
    "abebooks": {
        "name": "AbeBooks (rare & used)",
        "kind": "buy",
        "group": "rare-used",
        # kn = keyword search across AbeBooks' used/rare seller network.
        "url": "https://www.abebooks.com/servlet/SearchResults?kn={plus}",
    },
    "thriftbooks": {
        "name": "ThriftBooks (used)",
        "kind": "buy",
        "group": "rare-used",
        "url": "https://www.thriftbooks.com/browse/?b.search={plus}",
    },
    "ebay": {
        "name": "eBay (used & collectible)",
        "kind": "buy",
        "group": "rare-used",
        "url": "https://www.ebay.com/sch/i.html?_nkw={plus}&_sacat=267",  # 267 = Books
    },
    # --- ℹ️ Info / library ---------------------------------------------------
    "googlebooks": {
        "name": "Google Books",
        "kind": "info",
        "group": "info",
        "url": "https://books.google.com/books?q={plus}",
    },
    "goodreads": {
        "name": "Goodreads",
        "kind": "info",
        "group": "info",
        "url": "https://www.goodreads.com/search?q={plus}",
    },
    "openlibrary": {
        "name": "Open Library",
        "kind": "info",
        "group": "info",
        "url": "https://openlibrary.org/search?q={plus}",
        # With an ISBN, Open Library has a direct page for that edition:
        "isbn_url": "https://openlibrary.org/isbn/{isbn}",
    },
    "archive": {
        "name": "Archive.org (old & public-domain scans)",
        "kind": "info",
        "group": "info",
        "url": "https://archive.org/search?query={plus}",
    },
    "worldcat": {
        "name": "WorldCat (libraries worldwide)",
        "kind": "info",
        "group": "info",
        "url": "https://search.worldcat.org/search?q={plus}",
    },
}

GROUP_HEADINGS = {
    "buy-india": "🛒 Buy in India",
    "rare-used": "🏺 Rare / used / out-of-print",
    "info": "ℹ️  Info / library",
}

USER_AGENT = "BookHunter/1.1 (personal book-link tool; links only, no scraping)"


# ---------------------------------------------------------------------------
# ISBN handling. An ISBN is the fingerprint of one exact edition, so when
# we have a valid one we search by it directly — best for obscure books.
# ---------------------------------------------------------------------------
def clean_isbn(text):
    """Strip hyphens/spaces and an optional 'ISBN' prefix. Returns the
    bare candidate string, or '' if the text isn't ISBN-shaped at all."""
    if not text:
        return ""
    candidate = re.sub(r"(?i)^isbn(?:-1[03])?:?\s*", "", text.strip())
    candidate = re.sub(r"[-\s]", "", candidate).upper()
    if re.fullmatch(r"\d{9}[\dX]|\d{13}", candidate):
        return candidate
    return ""


def isbn_is_valid(isbn):
    """Checksum test, so a random 13-digit number isn't mistaken for an ISBN."""
    if len(isbn) == 13 and isbn.isdigit():
        total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(isbn))
        return total % 10 == 0
    if len(isbn) == 10:
        total = 0
        for i, char in enumerate(isbn):
            value = 10 if char == "X" else int(char)
            total += value * (10 - i)
        return total % 11 == 0
    return False


# ---------------------------------------------------------------------------
# Fuzzy title handling. Sellers list the same book under slightly different
# names, especially old/obscure ones. We keep your exact search AND build a
# broader one: no subtitle, no leading The/A/An, no punctuation/accents,
# author reduced to surname.
# ---------------------------------------------------------------------------
def strip_accents(text):
    """'Café' -> 'Cafe', so searches match plain-ASCII listings."""
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(char)
    )


def broad_query(title, author):
    """A looser version of the search, or '' if it ends up identical."""
    short_title = re.split(r"[:\-–—(]", title, maxsplit=1)[0]  # drop subtitle
    short_title = strip_accents(short_title)
    short_title = re.sub(r"(?i)^(the|a|an)\s+", "", short_title.strip())
    short_title = re.sub(r"[^\w\s]", " ", short_title)  # punctuation -> space
    short_title = re.sub(r"\s+", " ", short_title).strip()

    surname = ""
    if author:
        parts = strip_accents(author).replace(".", " ").split()
        if parts:
            surname = parts[-1]  # "Franz Kafka" -> "Kafka"

    # Only offer the broader search when the TITLE itself got simpler
    # (subtitle/article/punctuation removed). A surname-only change would
    # double the card for almost every book without helping much.
    cleaned_title = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", strip_accents(title))).strip()
    if short_title.lower() == cleaned_title.lower():
        return ""
    broad = f"{short_title} {surname}".strip()
    exact = build_query(title, author)
    return broad if broad and broad.lower() != exact.lower() else ""


def slugify(text):
    """Turn 'Verity Colleen Hoover!' into 'verity-colleen-hoover'."""
    text = strip_accents(text).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)  # anything not a letter/number -> -
    return text.strip("-")


def build_query(title, author):
    """The exact search words: title, plus author if given."""
    query = (title or "").strip()
    if author:
        query = f"{query} {author.strip()}".strip()
    return query


def build_links(query, site_keys, isbn=""):
    """Build one search link per requested site. Pure string work, no network.

    When a valid ISBN is known, the ISBN itself is the search term (exact
    edition), and sites with a direct ISBN page (Open Library) use it.
    """
    search_text = isbn if isbn else query
    forms = {
        "plus": urllib.parse.quote_plus(search_text),
        "slug": slugify(search_text),
        "enc": urllib.parse.quote(search_text),
        "isbn": isbn,
    }
    links = []
    for key in site_keys:
        site = SITES[key]
        template = site.get("isbn_url") if isbn and "isbn_url" in site else site["url"]
        links.append(
            {
                "site": key,
                "name": site["name"],
                "kind": site["kind"],
                "group": site["group"],
                "url": template.format(**forms),
            }
        )
    return links


# ---------------------------------------------------------------------------
# Optional live info (--live). Everything fails soft: any problem returns a
# plain-English note instead of crashing or guessing. If NOTHING is found
# live, the caller still prints every search link (the not-found fallback).
# ---------------------------------------------------------------------------
def _get_json(url, timeout=8):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def fetch_google_books_info(query, isbn="", timeout=8):
    """Ask the public Google Books API who this book is. No key needed."""
    search = f"isbn:{isbn}" if isbn else query
    api_url = "https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(
        {"q": search, "maxResults": 1}
    )
    try:
        data = _get_json(api_url, timeout)
    except urllib.error.HTTPError as error:
        return None, f"Google Books API unavailable (HTTP {error.code})."
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        return None, f"Google Books API unreachable ({error.__class__.__name__})."

    items = data.get("items") or []
    if not items:
        return None, "Google Books API found no match."

    info = items[0].get("volumeInfo", {})
    return (
        {
            "source": "Google Books API",
            "title": info.get("title"),
            "authors": info.get("authors", []),
            "published": info.get("publishedDate"),
            "pages": info.get("pageCount"),
            "info_link": info.get("infoLink"),
        },
        "Book info from the public Google Books API.",
    )


def fetch_openlibrary_info(query, isbn="", timeout=8):
    """Ask Open Library (archive.org's catalogue — strong on old/obscure
    books) who this book is. Public API, no key needed."""
    if isbn:
        api_url = f"https://openlibrary.org/isbn/{isbn}.json"
    else:
        api_url = "https://openlibrary.org/search.json?" + urllib.parse.urlencode(
            {"q": query, "limit": 1}
        )
    try:
        data = _get_json(api_url, timeout)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None, "Open Library has no record for that ISBN."
        return None, f"Open Library unreachable (HTTP {error.code})."
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        return None, f"Open Library unreachable ({error.__class__.__name__})."

    if isbn:
        if not data.get("title"):
            return None, "Open Library found no match."
        return (
            {
                "source": "Open Library",
                "title": data.get("title"),
                "authors": [],  # ISBN record lists author keys, not names
                "published": data.get("publish_date"),
                "pages": data.get("number_of_pages"),
                "info_link": f"https://openlibrary.org/isbn/{isbn}",
            },
            "Book info from Open Library.",
        )

    docs = data.get("docs") or []
    if not docs:
        return None, "Open Library found no match."
    doc = docs[0]
    return (
        {
            "source": "Open Library",
            "title": doc.get("title"),
            "authors": doc.get("author_name", []),
            "published": str(doc["first_publish_year"])
            if doc.get("first_publish_year")
            else None,
            "pages": doc.get("number_of_pages_median"),
            "info_link": "https://openlibrary.org" + doc["key"] if doc.get("key") else None,
        },
        "Book info from Open Library.",
    )


def check_site_reachable(url, timeout=8):
    """Politely check a search page exists. Respects robots.txt.

    Returns a short status string. We never log in, never solve captchas,
    never scrape prices — if a site says no, we accept it and keep the link.
    """
    parsed = urllib.parse.urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    # Step 1: ask robots.txt whether automated visits to this path are allowed.
    robot = urllib.robotparser.RobotFileParser()
    robot.set_url(robots_url)
    try:
        # Fetch robots.txt ourselves so we control the timeout
        # (RobotFileParser.read() has none and could hang).
        robots_request = urllib.request.Request(
            robots_url, headers={"User-Agent": USER_AGENT}
        )
        with urllib.request.urlopen(robots_request, timeout=timeout) as response:
            robot.parse(response.read().decode("utf-8", "replace").splitlines())
        if not robot.can_fetch(USER_AGENT, url):
            return "robots.txt says no automated check — open the link yourself"
    except Exception:
        # If robots.txt itself can't be read, be conservative and skip.
        return "couldn't read robots.txt — skipped live check, link still works"

    # Step 2: a single plain GET, just to see the status code.
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return f"reachable (HTTP {response.status})"
    except urllib.error.HTTPError as error:
        # 403/429 etc. = the site blocks bots. That's fine — humans can open it.
        return f"site blocks automated checks (HTTP {error.code}) — open the link yourself"
    except (urllib.error.URLError, TimeoutError) as error:
        return f"unreachable right now ({error.__class__.__name__}) — link still saved above"


# ---------------------------------------------------------------------------
# Pretty terminal card, grouped by shelf.
# ---------------------------------------------------------------------------
def _print_links(links, statuses):
    current_group = None
    for link in links:
        if link["group"] != current_group:
            current_group = link["group"]
            print(f"  {GROUP_HEADINGS[current_group]}")
        print(f"    {link['name']}")
        print(f"      {link['url']}")
        if statuses and link["site"] in statuses:
            print(f"      ↳ {statuses[link['site']]}")


def print_card(heading, links, broad_links=None, broad_text="",
               book_info=None, live_notes=None, statuses=None):
    print("╭" + "─" * 62 + "╮")
    print(f"  📚  BOOK HUNTER — {heading}")
    print("├" + "─" * 62 + "┤")

    if book_info:
        authors = ", ".join(book_info["authors"]) or "author not listed"
        print(f"  📖  {book_info['title']} by {authors}")
        extras = [f"via {book_info['source']}"]
        if book_info["published"]:
            extras.append(f"published {book_info['published']}")
        if book_info["pages"]:
            extras.append(f"{book_info['pages']} pages")
        print(f"      {' · '.join(extras)}")
        print("├" + "─" * 62 + "┤")

    _print_links(links, statuses)

    if broad_links:
        print("├" + "─" * 62 + "┤")
        print(f'  🔍 Broader search (fuzzy fallback): "{broad_text}"')
        print("     Use these if the exact search finds nothing — sellers")
        print("     often list old/obscure books under shorter names.")
        _print_links(broad_links, None)

    print("├" + "─" * 62 + "┤")
    if live_notes:
        for note in live_notes:
            print(f"  • {note}")
    print("  • Prices/stock live on the site — open a link to see today's real price.")
    print("╰" + "─" * 62 + "╯")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="📚 Book Hunter — search links for ANY book, on every major seller."
    )
    parser.add_argument("title_words", nargs="*", help='book title or ISBN, e.g. "Verity"')
    parser.add_argument("--title", help='book title, e.g. --title "Verity"')
    parser.add_argument("--author", help='author name, e.g. --author "Colleen Hoover"')
    parser.add_argument("--isbn", help="ISBN-10 or ISBN-13, hyphens okay")
    parser.add_argument(
        "--site",
        default="all",
        choices=["all"] + list(SITES.keys()),
        help="which site to search (default: all)",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="also try Google Books + Open Library APIs and polite site checks",
    )
    parser.add_argument("--json", action="store_true", help="output JSON instead of a card")
    args = parser.parse_args(argv)

    title = args.title or " ".join(args.title_words).strip()
    isbn = clean_isbn(args.isbn) if args.isbn else ""

    # An ISBN typed where the title goes is still an ISBN.
    if not isbn and title and clean_isbn(title):
        isbn, title = clean_isbn(title), ""

    if args.isbn and not isbn:
        parser.error(f'"{args.isbn}" does not look like an ISBN-10 or ISBN-13.')

    if not title and not isbn:
        if sys.stdin.isatty():
            title = input("📚 Which book are you hunting (title or ISBN)? ").strip()
            if clean_isbn(title):
                isbn, title = clean_isbn(title), ""
            else:
                author_input = input("✍️  Author (optional, Enter to skip): ").strip()
                if author_input and not args.author:
                    args.author = author_input
        if not title and not isbn:
            parser.error(
                'give a title or ISBN, e.g. --title "Verity" or --isbn 9781538724736'
            )

    notes = []
    if isbn and not isbn_is_valid(isbn):
        notes.append(
            f"⚠️  {isbn} fails the ISBN checksum — searching it as plain text anyway."
        )
        isbn_for_search = ""  # don't trust it as an exact-edition fingerprint
    else:
        isbn_for_search = isbn

    query = build_query(title, args.author) or isbn
    site_keys = list(SITES.keys()) if args.site == "all" else [args.site]
    links = build_links(query, site_keys, isbn=isbn_for_search)

    # Fuzzy fallback links (only makes sense for title searches, not ISBN).
    broad_text = broad_query(title, args.author) if title and not isbn_for_search else ""
    broad_links = build_links(broad_text, site_keys) if broad_text else []

    book_info, statuses = None, {}
    if args.live:
        # Try both info APIs; first hit wins, both notes are reported.
        for fetch in (fetch_google_books_info, fetch_openlibrary_info):
            info, note = fetch(query, isbn=isbn_for_search)
            notes.append(note)
            if info and not book_info:
                book_info = info
        if not book_info:
            notes.append(
                "Not found in live info sources — that does NOT mean the book "
                "doesn't exist (old/obscure books often aren't catalogued). "
                "All search links below still work; try the rare/used shelf "
                "and WorldCat."
            )
        for link in links:
            if link["kind"] == "buy":  # only check sellers, not info pages
                statuses[link["site"]] = check_site_reachable(link["url"])
    else:
        notes.append("Links-only mode (add --live for book info + site checks).")

    heading = title or f"ISBN {isbn}"
    if title and args.author:
        heading = f"{title} — {args.author}"
    if title and isbn:
        heading = f"{title} (ISBN {isbn})"

    if args.json:
        print(
            json.dumps(
                {
                    "title": title or None,
                    "author": args.author,
                    "isbn": isbn or None,
                    "isbn_valid": isbn_is_valid(isbn) if isbn else None,
                    "query": query,
                    "broad_query": broad_text or None,
                    "book_info": book_info,
                    "links": links,
                    "broad_links": broad_links,
                    "statuses": statuses,
                    "notes": notes,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print_card(heading, links, broad_links, broad_text, book_info, notes, statuses)
    return 0


if __name__ == "__main__":
    sys.exit(main())
