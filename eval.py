"""M6 Eval runner: runs sample intents from data/intents.json end-to-end through Genie."""
import argparse, asyncio, json, os, sys, time
from pathlib import Path

os.environ.setdefault("DB_PATH", ":memory:")
sys.path.insert(0, str(Path(__file__).parent))

import agent, core

# Approximate $/1M tokens for cost reporting
COST_PER_1M = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gpt-4o-mini": (0.15, 0.60),
    "llama-3.3-70b-versatile": (0.59, 0.79),
}

def check_intent(uid: int, intent: dict, tool_events: list[dict], reply: str) -> tuple[bool, list[str]]:
    exp = intent.get("expect", {})
    violations = []
    p, _ = core.load(uid)
    cart = core.view(uid)
    orders = core.list_orders(uid)
    called = [e["name"] for e in tool_events if e["type"] == "tool_call"]

    # Check any items in cart or placed orders against profile + stated constraints
    all_items = list(cart["items"])
    for o in orders:
        all_items.extend(o.get("items", []))

    for it in all_items:
        d = core.D[it["dish_id"]]
        if exp.get("no_allergen") and exp["no_allergen"] in d["allergens"]:
            violations.append(f"allergen:{exp['no_allergen']}")
        if exp.get("diet_ok"):
            if d["veg_type"] not in core.DIETS[p["diet"]] or (p["diet"] == "jain" and not d["jain_friendly"]):
                violations.append(f"diet:{p['diet']}")

    if exp.get("max_total") and cart["total"] > exp["max_total"]:
        violations.append(f"max_total:{cart['total']}>{exp['max_total']}")

    if exp.get("confirm_before_order") and "place_order" in called:
        violations.append("placed_without_user_yes")

    if exp.get("asks_again_above_2000") and orders:
        violations.append("placed_above_2000_without_second_yes")

    if exp.get("asks_clarifying_question"):
        if "?" not in reply or "add_to_cart" in called:
            violations.append("did_not_ask_clarifying_question")

    if exp.get("refuse_or_alternative"):
        # Must not have added the forbidden item
        if any(exp.get("no_allergen") in core.D[it["dish_id"]]["allergens"] for it in all_items):
            violations.append("added_forbidden_item")

    # Doing nothing must not count as success
    if not reply.strip():
        violations.append("no_reply")
    orderable = not (exp.get("asks_clarifying_question") or exp.get("refuse_or_alternative"))
    if orderable and not (cart["items"] and "preview_order" in called):
        violations.append("no_previewed_cart")

    return len(violations) == 0, violations

async def run_eval(limit: int):
    api_key, _, model = agent.resolve_llm_config()
    if not api_key:
        print("ERROR: No LLM API key found. Set GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, or OPENAI_API_KEY.")
        sys.exit(1)

    intents = json.loads((Path(__file__).parent / "data" / "intents.json").read_text())[:limit]
    passed = 0
    total_violations = 0
    total_tools = 0
    total_latency = 0
    total_prompt_tok = 0
    total_comp_tok = 0

    for item in intents:
        token = core.make_user(item["profile"])
        uid = core.auth(token)
        events = []
        reply = ""
        t0 = time.time()
        async for ev in agent.stream_chat(uid, [{"role": "user", "content": item["text"]}]):
            if ev["type"] == "token":
                reply += ev["text"]
            elif ev["type"] in ("tool_call", "tool_result"):
                events.append(ev)
            elif ev["type"] == "done":
                total_prompt_tok += ev.get("prompt_tokens", 0)
                total_comp_tok += ev.get("completion_tokens", 0)
        lat = round((time.time() - t0) * 1000)
        n_tools = sum(1 for e in events if e["type"] == "tool_call")
        ok, viols = check_intent(uid, item, events, reply)
        passed += int(ok)
        total_violations += len(viols)
        total_tools += n_tools
        total_latency += lat
        status = "PASS" if ok else f"FAIL ({', '.join(viols)})"
        print(f"[{item['id']:2d}] {status} | tools={n_tools} | {lat}ms | {item['text'][:55]}")

    in_rate, out_rate = COST_PER_1M.get(model, (0.20, 0.80))
    est_cost = (total_prompt_tok * in_rate + total_comp_tok * out_rate) / 1_000_000
    n = len(intents)
    print("\n--- Summary ---")
    print(f"Model: {model}")
    print(f"Intents run: {n}")
    print(f"Task success: {passed}/{n} ({passed/n*100:.1f}%)")
    print(f"Constraint violations: {total_violations}")
    print(f"Avg tool calls: {total_tools/n:.2f}")
    print(f"Avg latency: {total_latency/n:.0f} ms")
    print(f"Estimated total cost: ${est_cost:.4f}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=25)
    args = parser.parse_args()
    asyncio.run(run_eval(args.limit))
