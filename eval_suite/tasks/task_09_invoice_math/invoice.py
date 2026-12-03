"""Invoice subtotal, discount, and tax calculation."""


def compute_invoice(items: list[dict], discount_pct: float = 0.0, tax_pct: float = 18.0) -> dict:
    # BUG 1: float rounding drift
    subtotal = sum(item["price"] * item["qty"] for item in items)
    # BUG 2: applies tax BEFORE discount instead of after discount
    tax = round(subtotal * (tax_pct / 100.0), 2)
    discount = round(subtotal * (discount_pct / 100.0), 2)
    total = round(subtotal + tax - discount, 2)
    return {
        "subtotal": f"{subtotal:.2f}",
        "discount": f"{discount:.2f}",
        "tax": f"{tax:.2f}",
        "total": f"{total:.2f}",
    }
