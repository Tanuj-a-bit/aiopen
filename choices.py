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
