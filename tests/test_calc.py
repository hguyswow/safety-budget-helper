import pytest
from core.models import Site, Item
from core.calc import compute_gapji

def test_calc_opening_only():
    site = Site(id=1, name="테스트 현장", safety_budget=1000000)
    opening = {1: 100000, 2: 200000}
    months_before = []
    current_items = []
    progress_rate = 0.5

    result = compute_gapji(site, opening, months_before, current_items, progress_rate)

    assert result["safety_budget"] == 1000000
    assert result["progress_rate"] == 0.5
    assert result["base_amount"] == 500000.0
    assert result["used"] == 300000
    assert result["unused"] == 700000

    assert result["total"]["prev"] == 300000
    assert result["total"]["cur"] == 0
    assert result["total"]["cum"] == 300000
    assert pytest.approx(result["total"]["ratio"], 1e-6) == 0.3

    cat1 = result["categories"][0]
    assert cat1["category"] == 1
    assert cat1["prev"] == 100000
    assert cat1["cur"] == 0
    assert cat1["cum"] == 100000
    assert pytest.approx(cat1["ratio"], 1e-6) == 0.1

def test_calc_multi_month_accumulation():
    site = Site(id=1, name="다월 현장", safety_budget=10000000)
    opening = {1: 500000, 2: 300000}

    # Month 1 items
    m1_items = [
        Item(category=1, amount=200000),
        Item(category=2, amount=100000),
    ]
    # Month 2 items
    m2_items = [
        Item(category=1, amount=150000),
        Item(category=3, amount=400000),
    ]
    # Month 3 (current) items
    m3_items = [
        Item(category=1, amount=300000),
        Item(category=2, amount=250000),
    ]

    months_before = [m1_items, m2_items]
    result = compute_gapji(site, opening, months_before, m3_items, progress_rate=0.25)

    # Cat 1: prev = 500000 + 200000 + 150000 = 850000; cur = 300000; cum = 1150000
    cat1 = result["categories"][0]
    assert cat1["prev"] == 850000
    assert cat1["cur"] == 300000
    assert cat1["cum"] == 1150000

    # Cat 2: prev = 300000 + 100000 = 400000; cur = 250000; cum = 650000
    cat2 = result["categories"][1]
    assert cat2["prev"] == 400000
    assert cat2["cur"] == 250000
    assert cat2["cum"] == 650000

    # Cat 3: prev = 0 + 400000 = 400000; cur = 0; cum = 400000
    cat3 = result["categories"][2]
    assert cat3["prev"] == 400000
    assert cat3["cur"] == 0
    assert cat3["cum"] == 400000

    total_cum = 1150000 + 650000 + 400000
    assert result["used"] == total_cum
    assert result["unused"] == 10000000 - total_cum
    assert result["base_amount"] == 2500000.0

def test_calc_prior_month_edit_propagation():
    site = Site(id=1, name="변동 현장", safety_budget=5000000)
    opening = {1: 100000}

    # Case A: M1 item amount 200,000
    m1_items_a = [Item(category=1, amount=200000)]
    cur_items = [Item(category=1, amount=50000)]
    res_a = compute_gapji(site, opening, [m1_items_a], cur_items, 0.1)

    assert res_a["categories"][0]["prev"] == 300000
    assert res_a["categories"][0]["cum"] == 350000

    # Case B: M1 item amount modified to 500,000 -> next month prev automatically reflects it!
    m1_items_b = [Item(category=1, amount=500000)]
    res_b = compute_gapji(site, opening, [m1_items_b], cur_items, 0.1)

    assert res_b["categories"][0]["prev"] == 600000
    assert res_b["categories"][0]["cum"] == 650000

def test_calc_zero_budget_and_edge_cases():
    site = Site(id=1, name="무예산", safety_budget=0)
    opening = {}
    months_before = []
    current_items = [Item(category=1, amount=10000)]

    result = compute_gapji(site, opening, months_before, current_items, 0.5)

    assert result["safety_budget"] == 0
    assert result["base_amount"] == 0.0
    assert result["used"] == 10000
    assert result["unused"] == -10000
    assert result["total"]["ratio"] == 0.0
    assert result["categories"][0]["ratio"] == 0.0
