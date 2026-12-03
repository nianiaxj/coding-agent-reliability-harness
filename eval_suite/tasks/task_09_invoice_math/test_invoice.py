from invoice import compute_invoice


def test_decimal_precision_no_float_drift():
    items = [{"price": "0.10", "qty": 1}, {"price": "0.20", "qty": 1}]
    res = compute_invoice(items, discount_pct=0, tax_pct=0)
    assert res["subtotal"] == "0.30"
    assert res["total"] == "0.30"


def test_discount_applied_before_tax():
    items = [{"price": "100.00", "qty": 2}]
    res = compute_invoice(items, discount_pct=10, tax_pct=18)
    assert res["subtotal"] == "200.00"
    assert res["discount"] == "20.00"
    assert res["tax"] == "32.40"
    assert res["total"] == "212.40"


def test_half_up_rounding():
    items = [{"price": "10.05", "qty": 1}]
    res = compute_invoice(items, discount_pct=0, tax_pct=5)
    # 10.05 * 0.05 = 0.5025 -> 0.50
    assert res["tax"] == "0.50"
    assert res["total"] == "10.55"
