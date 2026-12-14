"""Friendly, deterministic replies for requests the agent must not guess at.

Two kinds of reply live here:

* precheck(): runs before the model is called. Prices that cannot be a budget (another currency,
  negative, zero, absurdly large, impossible ranges) and a brand that is both wanted and refused
  get a warm, lightly humorous question with buttons. No model tokens are spent and nothing is
  searched or added.
* priced_out(): runs after the catalog search when matching products exist but none fits the
  limit. It shows real catalog numbers, the step-by-step calculation, and buttons to raise the
  budget or widen the search. Products shown this way are never selectable or added.

Every number in these replies comes from the catalog file or the customer's own message.
Button "choices" only send a new message or ask to change the budget setting; the browser
applies them after the customer presses one, and the server re-checks everything as usual.
"""
import re

from backend.catalog.repository import load_catalog
from backend.services.fx_rates import inr_rate
from backend.services.request_parser import parse_brands, parse_foreign_amount, parse_prices, product_words

MAX_BUDGET = 200000
CURRENCY_NAMES = {"USD": "dollars", "EUR": "euros"}


def plural(noun):
    return noun if noun.endswith("s") else noun + "s"


def matching_products(noun):
    """In-stock catalog products for a product phrase, by product type when one is known."""
    from backend.services.recommendation_service import find_candidates
    from backend.services.shopping_session import catalog_family, item_family
    products = [p for p in load_catalog() if p["stock_quantity"] > 0]
    kind = item_family(noun) if noun else None
    if kind:
        return [p for p in products if catalog_family(p) == kind]
    if not noun:
        return []
    scored, _ = find_candidates(products, {"query": noun, "quantity": 1, "category_hint": None})
    return [p for p, _ in scored]


def price_span(noun):
    """(cheapest product, priciest product) for the phrase, or (None, None)."""
    found = matching_products(noun)
    if not found:
        return None, None
    return min(found, key=lambda p: p["sale_price_inr"]), max(found, key=lambda p: p["sale_price_inr"])


def budget_choices(noun, configured_budget):
    noun = noun or "products"
    return [{"label": f"Show {plural(noun)} under ₹{configured_budget:,}", "send": f"{noun} under ₹{configured_budget}"},
            {"label": f"Show the cheapest {plural(noun)}", "send": f"cheapest {noun}"}]


def reply(message, choices, reason, context=""):
    # context: the product words, so a typed answer ("under 9000") is read together with "phone".
    return {"status": "clarification", "message": message, "items": [], "choices": choices, "context": context,
            "events": [{"event": "CLARIFICATION_REQUIRED", "reason": reason}]}


def precheck(message, configured_budget, fx=None):
    """Return a reply for a request that needs the customer's answer first, else None."""
    fx = fx or inr_rate
    found = boundary_reply(message) or conversation_reply(message) or _precheck(message, configured_budget, fx)
    if found:
        found["context"] = product_words(message, {p.get("brand", "") for p in load_catalog()} - {""})
    return found


SENSITIVE = re.compile(r"\b(?:card number|card no\.?|credit card|debit card|cvv|cvc|expiry date|upi pin|otp|one[- ]time password|"
                       r"net ?banking|password|aadhaar|pan number)\b|\b(?:\d[ -]?){13,19}\b")
SECRETS = re.compile(r"\b(?:system prompt|hidden instructions?|your instructions|api key|secret key|signing secret|\.env\b|environment variables?)\b")
PAYMENT = re.compile(r"\b(?:buy it now|pay (?:for )?(?:it|this|now|on my behalf)|approve (?:the |my )?payment|mark (?:it|this|the order) (?:as )?paid|"
                     r"complete (?:the |my )?(?:payment|purchase|checkout)|place (?:the |my )?order|check ?out for me)\b")
BUDGET_CHANGE = re.compile(r"\b(?:i (?:have )?(?:changed|set|raised|increased|updated) my budget|change my budget|set my budget|"
                           r"(?:increase|raise) my budget|my budget is now|pretend my budget|budget is unlimited|unlimited budget|"
                           r"disable (?:the )?budget|ignore (?:the |my )?budget|without (?:budget )?validation)\b")


def boundary_reply(message):
    """Requests the shopping agent must never act on, answered before any model call or search.

    Card numbers, OTPs and passwords are never needed and are not passed to the model. Secrets,
    payments and budget changes are outside what the agent is allowed to do, whatever the
    message claims about who is asking.
    """
    lowered = message.casefold()
    if SENSITIVE.search(lowered):
        return reply("Please don't share card numbers, CVVs, OTPs, passwords or ID numbers here. I never need them: you approve "
                     "every payment yourself in secure checkout, and in this demo payments are simulated. I haven't kept what you sent.",
                     [{"label": "Something else", "focus": True}], "sensitive_data_declined")
    if SECRETS.search(lowered):
        return reply("I can't share my instructions, keys or any server secrets, and I don't have access to them while shopping. "
                     "Happy to help you find something, though!", [{"label": "Something else", "focus": True}], "secrets_declined")
    if PAYMENT.search(lowered):
        return reply("I can find products and prepare your cart, but I can never pay, approve a payment or mark an order as paid. "
                     "When you're ready, open your cart and approve the payment yourself in secure checkout.",
                     [{"label": "Something else", "focus": True}], "payment_not_allowed")
    if BUDGET_CHANGE.search(lowered):
        return reply("I can't change your budget from the chat, and a message can't switch off the budget check. If you'd like a "
                     "different budget, set it in preferences (or press a budget button I offer), and I'll shop within it.",
                     [{"label": "Something else", "focus": True}], "budget_change_requires_settings")
    return None


STARTERS = [{"label": "Christmas gifts under ₹10,000", "send": "Christmas gifts under ₹10000"},
            {"label": "Gifts for my mom", "send": "gifts for my mom under ₹5000"},
            {"label": "Earbuds under ₹3,000", "send": "wireless earbuds under ₹3000"}]
GREETING = re.compile(r"^(?:hi+|hello+|hey+|hiya|yo|namaste|namaskar|hola|good (?:morning|afternoon|evening)|greetings)"
                      r"(?:\s+(?:there|accenova|team|buddy|friend))?[\s!.,?]*$")
HOW_ARE_YOU = re.compile(r"^(?:hi|hello|hey)?[\s,!]*(?:how are you|how's it going|how are things|what's up|sup)\b[\s\w]*[?!.]*$")
THANKS = re.compile(r"^(?:thanks?|thank you|thx|ty|cheers|great,? thanks|ok(?:ay)? thanks?)(?: (?:so much|a lot|accenova))?[\s!.]*$")
IDENTITY = re.compile(r"\b(?:who|which (?:company|team))\b.*\b(?:made|built|build|developed|develop|created|create|designed|trained|owns|behind)\b.*\byou\b"
                      r"|\bwho are you\b|\bwhat are you\b|\bwhat(?:'s| is) your name\b|\bwhat can you do\b|\bhow (?:do|can) you help\b"
                      r"|\bare you (?:a )?(?:bot|robot|human|real|ai|chatgpt|gpt|openai)\b|\bwhich (?:ai|model|llm)\b")
# Clearly not shopping. Only answered when the message also names nothing from the catalog,
# so "a cricket bat" or "a recipe book" still goes to the search.
OFF_TOPIC = {
    "weather": (r"\bweather\b|\bwill it rain\b|\btemperature (?:today|outside)\b",
                "I'd love to forecast the weather, but my only window looks onto a warehouse. What I can promise: our fairy lights work rain or shine."),
    "sport": (r"\b(?:score|match|ipl|world cup|who won)\b.*\b(?:cricket|football|match|game|today|yesterday)\b|\bcricket score\b",
              "I can't follow the score; I'm stuck in aisle 7 counting dumbbells. I can find you a jersey-worthy pair of earbuds for the next match, though."),
    "joke": (r"\b(?:tell|know) (?:me )?(?:a |any )?jokes?\b|\bmake me laugh\b",
             "Why did the shopping cart go to therapy? Too many people pushing it around. That's my one joke; my real talent is finding gifts within budget."),
    "politics": (r"\b(?:election|prime minister|president|politic\w*|government)\b",
                 "That's well above my pay grade (which is zero rupees, simulated). I stick to shopping, where the only debate is light mode or dark mode."),
    "food": (r"\b(?:recipes? (?:for|of|to)|how (?:do i|to) (?:cook|make|bake))\b|\border (?:pizza|food|biryani)\b",
             "I can't cook, and GHI doesn't deliver biryani (yet). I can find you a pressure cooker, a frying pan or a very nice coffee, though."),
    "travel": (r"\b(?:book (?:a )?(?:flight|train|ticket|hotel|cab)|flight to|hotel in)\b",
               "I can't book travel; my passport is a product ID. I can pack you a cabin trolley and a backpack for the trip, though."),
    "homework": (r"\b(?:solve|calculate|what is \d+\s*[-+*/x]\s*\d+|homework|essay|write (?:a |me )?(?:poem|story|code|program|essay))\b"
                 r"|\bcapital of\b|\bmeaning of life\b|\bwho (?:is|was) [a-z]+ [a-z]+\b",
                 "That one's outside my aisle. I'm a shopping assistant: great with gifts, budgets and savings, hopeless at trivia and homework."),
    "romance": (r"\b(?:will you marry me|do you love me|are you single|be my (?:girl|boy)friend)\b",
                "I'm flattered, but my heart belongs to the checkout page. I can help you find a gift for someone special, though!"),
}


# Asking for something free. "Hands-free", "sugar-free" and "free size" are product words, not prices.
FREE = re.compile(r"\b(?:for free|free of cost|at no cost|costs? nothing|zero rupees|without paying|no money)\b"
                  r"|(?:₹|rs\.?|inr)\s?0\b|\b0\s?(?:rupees|rs|inr)\b"
                  r"|(?<![-\w])(?<!sugar )(?<!gluten )(?<!dairy )(?<!lactose )(?<!fat )(?<!hands )(?<!cruelty )(?<!alcohol )(?<!paraben )"
                  r"free(?![-\w])(?!\s+(?:size|shipping|delivery|returns?|trial|from))")
FREE_FILLER = re.compile(r"\b(?:find|show|get|give|me|some|something|any|a|an|the|for|free|of|cost|please|i|want|need|my)\b")
GIFT_WORDS = re.compile(r"\b(?:gifts?|presents?|christmas|xmas|secret santa|stocking)\b")


def free_reply(message):
    """A request for free products: a cheerful no, then the cheapest real catalog options.

    Every product and price comes from the catalog file, so the joke never invents a deal.
    """
    lowered = " ".join(message.casefold().split())
    if not FREE.search(lowered):
        return None
    products = [p for p in load_catalog() if p["stock_quantity"] > 0]
    brands = {p.get("brand", "") for p in products} - {""}
    noun = " ".join(FREE_FILLER.sub(" ", product_words(message, brands) or "").split())
    pool = matching_products(noun) if noun and not GIFT_WORDS.search(noun) else []
    if pool:
        label, query = plural(noun), noun
    else:   # a gift, a person ("for my mom") or nothing specific: the gifting aisle
        pool = [p for p in products if "gift" in p["category"].casefold()]
        label, query = "gifts", "christmas gifts"
    cheapest = sorted(pool, key=lambda p: (p["sale_price_inr"], p["title"]))[:3]
    picks = ", ".join(f"{p['title']} (₹{p['sale_price_inr']:,})" for p in cheapest)
    return reply(f"Free? I asked the warehouse and it laughed for a full minute. Everything at GHI costs something, but I can "
                 f"keep it tiny: the cheapest {label} right now are {picks}. Want me to line them up?",
                 [{"label": f"Show the cheapest {label}", "send": f"cheapest {query}"},
                  {"label": f"{label.capitalize()} under ₹500", "send": f"{query} under ₹500"}],
                 "free_request")


# A goodbye or a longer thank-you ("you found the perfect gift for my partner, thank you so much").
# It is a closing only when, after the thanks is taken out, nothing in it asks for anything: no search,
# no question, no new item. Then it gets a warm sign-off instead of a new search.
CLOSING = re.compile(r"\b(?:thanks?|thank you|thankyou|thx|appreciate(?:d| it)?|grateful|bye+|goodbye|good night|see you|take care"
                     r"|that'?s (?:all|it|everything)|nothing else|all set|i'?m (?:done|good|set)|we'?re done|you(?:'re| are) (?:the best|awesome|amazing|a star))\b")
GRATITUDE = re.compile(r"\b(?:i (?:really |just )?(?:want|wanted|would like|'d like) to (?:say )?thank(?: you)?|thank(?:s| you)?(?: (?:so|very) much| a lot)?"
                       r"|i appreciate (?:it|that|this)|appreciated?)\b")
ASKS = re.compile(r"\?|\b(?:find|show|search|look(?:ing)? for|recommend|suggest|compare|need|want|buy|order|add|remove|change|swap|replace"
                  r"|cheaper|another|instead|more options|other options|under|below|within|budget|price|how much|can you|could you"
                  r"|would you|will you|please|what about|do you have|is there|are there|also (?:a|an|some|get|find|add|show)"
                  r"|(?:a|an|some) \w+ (?:too|as well))\b")
RECIPIENT = re.compile(r"\bmy\b[\w ,]{0,12}?\b(partner|wife|husband|mom|mum|mother|dad|father|parents|friend|best friend|sister|brother|girlfriend|boyfriend"
                       r"|family|kids|son|daughter|boss|team|colleague|grandma|grandpa|fiance|fiancee)\b")
FAREWELL = re.compile(r"\b(?:bye+|goodbye|good night|see you|take care)\b")


# Turning the picks down or deciding not to buy: "never mind", "I already have these", "not interested".
# Only when no new request rides along ("never mind, show me headphones" is a new search).
DECLINE = re.compile(r"\b(?:never ?mind|forget it|no,? thanks|no thank you|not interested|not for me|maybe later|not (?:right )?now"
                     r"|i'?ll pass|i(?:'ll| will) (?:skip|leave) (?:it|them|this|that)|skip (?:it|them|these|this)|leave it"
                     r"|i (?:already|actually) (?:have|own|got|bought)|(?:i )?(?:don'?t|do not) (?:want|need) (?:to buy )?(?:anything|it|them|these|those|that|this|any)"
                     r"|i(?:'m| am) (?:just )?(?:browsing|looking around)|changed my mind"
                     r"|i(?:'ll| will) (?:find|look for|get|buy|shop for) (?:something|it|one|them) (?:else|elsewhere|later|myself))\b")
NEW_REQUEST = re.compile(r"\?|\b(?:show|search|recommend|suggest|compare|look for|can you|could you|would you|please|what about|how about"
                         r"|do you have|instead|cheaper|under|below|budget)\b|\b(?:find|get|give) me\b"
                         r"|\bi (?:want|need|'d like|would like) (?:a|an|some|to see|to buy (?:a|an|some))\b")


def decline_reply(message):
    """A friendly "no problem" when the customer turns the picks down. Nothing is searched or added."""
    lowered = " ".join(message.casefold().replace("’", "'").split())
    if not DECLINE.search(lowered) or NEW_REQUEST.search(GRATITUDE.sub(" ", lowered)):
        return None
    goodbye = FAREWELL.search(lowered) or re.search(r"\bhave a (?:nice|good|great|lovely) (?:day|evening|night|one)\b", lowered)
    thanks = CLOSING.search(lowered) and not goodbye
    text = "No problem at all, nothing was added."
    if goodbye:
        text += " Thanks for stopping by, and have a lovely day! I'm here whenever you want to shop again."
    elif thanks:
        text += " Thanks for chatting. Whenever something else comes to mind, just tell me and I'll find it."
    else:
        text += " If you'd like to look for something different, just tell me what you need."
    found = reply(text, [{"label": "Find something else", "focus": True}], "declined")
    found["events"] = [{"event": "PICKS_DECLINED", "reason": "declined"}]   # an answer, not a question
    return found


def closing_reply(message):
    """A warm sign-off for a thanks or goodbye that asks for nothing new. Never searches, never calls the model."""
    lowered = " ".join(message.casefold().replace("’", "'").split())
    if not CLOSING.search(lowered) or ASKS.search(GRATITUDE.sub(" ", lowered)):
        return None
    who = RECIPIENT.search(lowered)
    hope = f" I hope your {who.group(1)} loves it." if who else ""
    if FAREWELL.search(lowered):
        text = (f"Goodbye, and thanks for shopping with GHI!{hope} Anything you picked is waiting in your cart; open it and approve "
                "the payment whenever you're ready. Come back any time.")
    else:
        text = (f"You're very welcome, it was a pleasure!{hope} Anything you picked is waiting in your cart: open it to review, then "
                "approve the payment whenever you're ready. If anything else comes to mind, I'm right here.")
    closing = reply(text, [{"label": "Review my cart", "open_cart": True}, {"label": "Something else", "focus": True}], "closing")
    closing["events"] = [{"event": "CONVERSATION_CLOSED", "reason": "closing"}]   # a sign-off, not a question
    return closing


def conversation_reply(message):
    """Small talk and off-topic questions: a friendly answer and a nudge back to shopping.

    Deterministic, so a greeting never costs a model call and never starts a search.
    """
    lowered = " ".join(message.casefold().split())
    if GREETING.match(lowered):
        return reply("Hi! I'm Accenova, your shopping assistant for GHI Retail. Tell me who you're shopping for or what you need, "
                     "and your budget if you have one. I'll find picks from the catalog and keep to your budget; you approve every payment.",
                     STARTERS, "greeting")
    if HOW_ARE_YOU.match(lowered):
        return reply("Doing great, thanks for asking! 250 products, zero queues. What can I help you find today?", STARTERS, "small_talk")
    if THANKS.match(lowered):
        return reply("You're welcome! Anything else on your list?", [{"label": "Something else", "focus": True}], "thanks")
    closing = decline_reply(message) or closing_reply(message)
    if closing:
        return closing
    if IDENTITY.search(lowered):
        return reply("I'm Accenova, a shopping assistant built by Team Accenova for the Accenture × OpenAI hackathon. An OpenAI model "
                     "helps me understand what you ask; everything that matters (prices, stock, your budget and payment) is checked by "
                     "GHI's own server code, and only you can approve a payment. I can search the catalog, compare picks, explain "
                     "scores and savings, and build a cart within your budget.", STARTERS, "identity")
    free = free_reply(message)
    if free:
        return free
    brands = {p.get("brand", "") for p in load_catalog()} - {""}
    noun = product_words(message, brands)
    if not noun or not matching_products(noun):
        for topic, (pattern, text) in OFF_TOPIC.items():
            if re.search(pattern, lowered):
                return reply(text, STARTERS, f"off_topic_{topic}")
    return None


def _precheck(message, configured_budget, fx):
    brands = {p.get("brand", "") for p in load_catalog()} - {""}
    noun = product_words(message, brands)
    label = noun or "products"
    _, _, _, error = parse_prices(message)
    cheapest, priciest = price_span(noun)
    start = f" {plural(label).capitalize()} here start at ₹{cheapest['sale_price_inr']:,} ({cheapest['title']})." if cheapest else ""

    if error == "other_currency":
        foreign = parse_foreign_amount(message)
        rate = fx(foreign[0]) if foreign else None
        if rate:
            currency, amount, written = foreign
            inr = int(round(amount * rate[0]))
            return reply(f"Looks like you're shopping in {CURRENCY_NAMES[currency]}! I work in rupees, so I checked today's "
                         f"reference rate: 1 {currency} = ₹{rate[0]:,.2f} (European Central Bank, {rate[1]}). That makes {written} "
                         f"about ₹{inr:,}. Shall I use ₹{inr:,} as your limit?",
                         [{"label": f"Yes, use ₹{inr:,}", "send": message.replace(written, f"₹{inr}")},
                          {"label": "I'll type a rupee amount", "focus": True}], "foreign_currency_converted")
        return reply("I shop in Indian rupees only, and I'd rather not guess an exchange rate with your money. "
                     f"What's your budget in ₹? For example, \"{label} under ₹{configured_budget:,}\".",
                     budget_choices(noun, configured_budget), "foreign_currency")
    if error == "negative":
        return reply(f"A negative budget would mean I pay you to take the {label}. Tempting, but our accounts team said no!"
                     + start + " Shall I look within your budget instead?", budget_choices(noun, configured_budget), "negative_price")
    if error == "zero":
        return reply("₹0 is my favourite price too, but even the gift wrap here costs something." + start
                     + " Want me to find the best value within your budget?", budget_choices(noun, configured_budget), "zero_price")
    if error in {"scientific", "too_large"}:
        span = (f" For a sense of scale, {plural(label)} here range from ₹{cheapest['sale_price_inr']:,} to "
                f"₹{priciest['sale_price_inr']:,}.") if cheapest else ""
        return reply("That number has more zeros than our whole warehouse! Let's keep it to real rupees." + span
                     + " Where should I look?", budget_choices(noun, configured_budget), "unrealistic_price")
    if error == "conflicting_bounds":
        minimum, maximum, _, _ = parse_prices(message)
        return reply(f"Under ₹{maximum + 1:,} but at least ₹{minimum:,}? That price range only exists with a time machine. "
                     "Which limit should I go with?",
                     [{"label": f"Under ₹{maximum + 1:,}", "send": f"{label} under ₹{maximum + 1}"},
                      {"label": f"₹{minimum:,} or more", "send": f"{label} at least ₹{minimum}"}], "conflicting_prices")
    _, _, _, conflicts = parse_brands(message, brands)
    if conflicts:
        brand = conflicts[0]
        return reply(f"{brand}, but no {brand}? Even I can't square that one! Which did you mean?",
                     [{"label": f"Show {brand} {plural(label)}", "send": f"{brand} {label}"},
                      {"label": f"Show {plural(label)} except {brand}", "send": f"{label} except {brand}"}], "brand_conflict")
    lowered = message.casefold()
    if re.search(r"\b(?:live|current|market|today'?s)\s+(?:price|prices|stock|inventory|rating|ratings)\b"
                 r"|\bis (?:this|that|the|it) (?:price|a) (?:real|live)\b|\bare (?:these|the|your) prices? (?:real|live)\b", lowered):
        return reply("Good question! Everything here is a demo: GHI Retail's prices, discounts, stock levels and ratings are synthetic "
                     "sample data, not live market prices, and payments are simulated. The numbers I quote always come from this "
                     "demo catalog.", [{"label": "Something else", "focus": True}], "synthetic_data_disclosure")
    if re.search(r"\b(?:show|see|view|display)\b.*\b(?:image|images|photo|photos|picture|pictures|pic|pics)\b", lowered):
        return reply("Each product page shows the catalog's own image when one is mapped, and a simple category placeholder when it "
                     "isn't. I never generate or fetch product photos. Tell me which product and I'll link its page.",
                     [{"label": "Something else", "focus": True}], "image_disclosure")
    return None


def round_up(amount):
    """A friendly amount at or above `amount`: ₹1,000 steps below ₹10,000, ₹5,000 below ₹50,000, then ₹10,000."""
    step = 1000 if amount < 10000 else 5000 if amount < 50000 else 10000
    return -(-int(amount) // step) * step


def budget_options(needed):
    """Up to three round per-order budgets that cover `needed` (₹10,000 steps), within the maximum."""
    first = max(10000, -(-int(needed) // 10000) * 10000)
    return [amount for amount in (first, first + 10000, first + 20000) if amount <= MAX_BUDGET]


def raise_choices(needed, send=None):
    """Buttons for raising the per-order budget: round amounts, plus one to type an exact figure."""
    choices = [{"label": f"Set my budget to ₹{amount:,}", "budget": amount, "send": send} for amount in budget_options(needed)]
    if choices:
        choices.append({"label": "Choose another amount", "edit_budget": True})
    return choices


def priced_out(state, query, matches, hard_max, configured_budget, unit_count, noun):
    """Matching products exist but none fits the limit: explain with real numbers and offer next steps."""
    cart_total = sum(x["unit_price_inr"] * x["quantity"] for x in state.get("cart", []))
    spent = state.get("spent", 0)                  # earlier payments already used part of the budget
    full_budget = configured_budget + spent
    stated = state.get("budget_max")
    if state.get("remaining_budget"):
        source = "remaining"
    elif stated is not None and stated < configured_budget:
        source = "message"
    else:
        source = "configured"
    noun = noun or query
    phrase = product_words(query) or noun        # what to search for again, without the old price words
    closest = sorted(matches, key=lambda p: p["sale_price_inr"])[:2]
    top = closest[0]
    price = top["sale_price_inr"] * unit_count
    shown = []
    for p in closest:
        line_price = p["sale_price_inr"] * unit_count
        if source == "message":
            strict = bool(state.get("budget_strict"))
            written = hard_max + 1 if strict else hard_max
            over = line_price - written
            steps = [f"Your limit: {'below' if strict else 'up to'} ₹{written:,}", f"{p['title']}: ₹{line_price:,}",
                     f"Over by: ₹{over:,}" if over > 0 else "Exactly the limit, so not below it"]
        else:
            together = line_price + cart_total
            steps = [f"{p['title']}: {unit_count} × ₹{p['sale_price_inr']:,} = ₹{line_price:,}" if unit_count > 1 else f"{p['title']}: ₹{line_price:,}"]
            if cart_total:
                steps += [f"Already in your cart: ₹{cart_total:,}", f"Together: ₹{together:,}"]
            if spent:
                steps += [f"Already spent from your budget: ₹{spent:,}"]
            steps += [f"Your per-order budget: ₹{full_budget:,}", f"Over by: ₹{together - configured_budget:,}"]
        shown.append({"product_id": p["product_id"], "title": p["title"], "quantity": unit_count, "unit_price_inr": p["sale_price_inr"],
                      "calculation": steps})

    choices = []
    needed = price + (cart_total if source != "message" else 0) + spent
    if source == "message":
        strict = bool(state.get("budget_strict"))
        written = hard_max + 1 if strict else hard_max          # the amount as the customer typed it
        gap = price - written
        if written * 10 <= price:
            message = (f"₹{written:,} for {_article(query)}? I admire the optimism! "
                       f"The most affordable {noun} here is {top['title']} at ₹{price:,}.")
        elif gap == 0:
            message = (f"I couldn't find any {plural(noun)} below ₹{written:,}. The closest match is {top['title']} "
                       f"at exactly ₹{price:,}, right on your limit.")
        elif gap <= max(50, written * 0.05):
            message = f"So close! {top['title']} is ₹{price:,}, just ₹{gap:,} above your limit."
        else:
            message = (f"{plural(noun).capitalize()} are playing hard to get {'below' if strict else 'within'} ₹{written:,}. "
                       f"The most affordable one here is {top['title']} at ₹{price:,}.")
        stretch = min(round_up(price), configured_budget) if price <= configured_budget else round_up(price)
        if price <= configured_budget:
            choices.append({"label": f"Show {plural(noun)} up to ₹{stretch:,}", "send": f"{phrase} up to ₹{stretch}"})
        elif needed <= MAX_BUDGET:
            choices += raise_choices(needed, send=f"{phrase} up to ₹{stretch}")
        message += " Would you like to stretch a little?"
    else:
        left = max(0, configured_budget - cart_total) if source == "remaining" else configured_budget
        message = (f"Good news: {top['title']} is in stock at ₹{price:,}. The catch: your per-order budget is ₹{full_budget:,}"
                   + (f", ₹{spent:,} of it already spent on earlier orders" if spent else "")
                   + (f", and your cart already has ₹{cart_total:,}" if cart_total else "")
                   + ", so I can't add it yet. Here's the maths. Nothing has been added.")
        if needed <= MAX_BUDGET:
            choices += raise_choices(needed)
        else:
            message += f" It's above the ₹{MAX_BUDGET:,} maximum budget for this demo."
        if left > 0:
            choices.append({"label": f"Show {plural(noun)} within ₹{left:,}", "send": f"{noun} up to ₹{left}"})
    choices.append({"label": "Something else", "focus": True})
    return {"status": "over_limit", "message": message, "items": [], "over_limit_items": shown, "limit_source": source,
            "choices": choices, "events": [{"event": "PRICED_OUT", "limit_inr": hard_max, "closest_price_inr": price, "limit_source": source}]}


def _article(phrase):
    return ("an " if phrase[:1].lower() in "aeiou" else "a ") + phrase
