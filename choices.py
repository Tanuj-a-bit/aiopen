"""Deterministic replies and tap-to-answer buttons, so ambiguity never depends on the model."""
import re
import core

LIFT = re.compile(r"\b(no (budget|price)( limit)?|any (price|budget)|budget (is fine|doesn'?t matter)|no limit)\b", re.I)
FINE = re.compile(r"\b(it'?s (fine|ok(ay)?)|its (fine|ok(ay)?)|that'?s (fine|ok(ay)?))\b", re.I)
QTY = re.compile(r"(?:(?:it'?s? ?(?:fine|ok(?:ay)?)|no budget(?: limit)?)[\s,]*)?(?:make|change) (?:it )?(?:to )?(\d{1,2})[\s.!]*", re.I)
KEEP = re.compile(r"keep( it| (my |the )?(current )?(cart|one))?[\s.!]*", re.I)

def opt(label, send):
    return {"label": label, "send": send}

def over_budget(uid, qty, limit):
    """Buttons for a quantity that breaks the stated limit, or None if it fits."""
    items = core.load(uid)[1]["items"]
    last = list(items)[-1]
    d = core.D[last]
    rest = sum(core.D[i]["price"] * q for i, q in items.items() if i != last)
    total = rest + d["price"] * qty
    if limit is None or total <= limit:
        return None
    fits = max((limit - rest) // d["price"], 0)
    text = f"{qty} × {d['name']} makes it ₹{total}, ₹{total - limit} over your ₹{limit} budget. Which should I do?"
    opts = [opt(f"Add all {qty} · ₹{total}", f"No budget limit, make it {qty}")]
    if fits:
        opts.append(opt(f"{fits} fit · ₹{rest + d['price'] * fits}", f"make it {fits}"))
    return text, opts

def from_search(uid, dishes, reply=""):
    """Up to three one-tap picks. Says so when a pick would replace the cart."""
    items = core.load(uid)[1]["items"]
    here = {core.D[i]["restaurant_id"] for i in items}
    out = []
    # cards follow the dishes the reply talks about, in the same order
    low = reply.lower()
    base = lambda d: core.base_name(d["name"])
    named = sorted((d for d in dishes if base(d) in low and d["dish_id"] not in items), key=lambda d: low.index(base(d)))
    for d in list({base(d): d for d in reversed(named)}.values())[::-1][:3]:
        swap = bool(here) and here != {d["restaurant_id"]}
        label = f"{d['name']} · ₹{d['price']}" + (" (replaces cart)" if swap else "")
        out.append(opt(label, f"{'Clear my cart and add' if swap else 'Add'} {d['name']}")
                   | {"dish": {k: d[k] for k in ("name", "restaurant", "price", "rating", "eta_minutes")}, "swap": swap})
    if out and items:
        out.append(opt("Keep my cart", "keep my cart"))
    return out

# ---- Cuisine buttons: only ones that return dishes for this user right now ----
NOT_CARRIED = ("italian", "mexican", "thai", "japanese", "continental", "korean")

def cuisines():
    return sorted({r["cuisine"] for r in core.R.values()})

def open_cuisines(uid, max_price=None, avoid=()):
    """Checked with the same search a tap runs, so a button never leads to nothing."""
    return [c for c in cuisines()
            if core.search(uid, cuisine=c, max_price=max_price, avoid_allergens=list(avoid), limit=1)]

def cuisine_buttons(uid, max_price=None, avoid=()):
    return [opt(c, c) for c in open_cuisines(uid, max_price, avoid)]

def asked_cuisine(text):
    """The cuisine, if the whole message is just a cuisine (a button tap or one typed word)."""
    names = "|".join(map(re.escape, [c.lower() for c in cuisines()] + list(NOT_CARRIED)))
    m = re.fullmatch(rf"({names})( food)?(,? no (budget )?limit)?[\s.!]*", text.strip(), re.I)
    return m and m.group(1).lower()

def cuisine_reply(uid, asked, max_price, avoid):
    """(text, buttons) for a cuisine request, without calling the model."""
    name = next((c for c in cuisines() if c.lower() == asked), None)
    if name:
        hits = core.search(uid, cuisine=name, max_price=max_price, avoid_allergens=list(avoid), limit=20)
        found = list({core.base_name(d["name"]): d for d in reversed(hits)}.values())[::-1][:3]  # best of each dish
        if found:
            text = f"{name} options open now: " + ", ".join(d["name"] for d in found) + "."
            return text, from_search(uid, found, text.lower())
        if max_price is not None and core.search(uid, cuisine=name, avoid_allergens=list(avoid), limit=1):
            return (f"No {name} dishes within ₹{max_price} right now.",
                    [opt(f"Show {name} without a limit", f"{name}, no limit")] + cuisine_buttons(uid, max_price, avoid))
        text = f"Nothing from {name} is available for you right now."
    else:
        text = f"Twiggy doesn't have {asked.title()} food."
    buttons = cuisine_buttons(uid, max_price, avoid)
    return text + (" These have dishes now:" if buttons else " No other cuisine has dishes right now either."), buttons
