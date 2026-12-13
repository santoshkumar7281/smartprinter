from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.billing import PricingRule
from app.models.shop import Shop, ShopSetting
from app.services.documents import parse_page_range

TWO_PLACES = Decimal("0.01")


def quantize_money(amount: Decimal) -> Decimal:
    return amount.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass
class PricedLineItem:
    filename: str
    page_count: int
    selected_page_count: int
    copies: int
    color_mode: str
    sides: str
    paper_size: str
    page_range: str
    orientation: str
    unit_price_per_page: Decimal
    line_total: Decimal


@dataclass
class PriceQuoteResult:
    currency: str
    total_pages: int
    bw_pages: int
    color_pages: int
    total_copies: int
    estimated_price: Decimal
    items: List[PricedLineItem]


def resolve_unit_price(
    settings: ShopSetting,
    rules: List[PricingRule],
    *,
    paper_size: str,
    color_mode: str,
    sides: str,
    billable_pages: int,
) -> Decimal:
    # 1. Check explicit active PricingRule overrides (most specific match first)
    matching_rules = [
        r
        for r in rules
        if r.is_active
        and r.paper_size.upper() == paper_size.upper()
        and r.color_mode.lower() == color_mode.lower()
        and r.sides.lower() == sides.lower()
        and r.min_pages <= billable_pages
        and (r.max_pages is None or billable_pages <= r.max_pages)
    ]
    if matching_rules:
        # Pick highest min_pages tier (volume discount rule)
        matching_rules.sort(key=lambda r: r.min_pages, reverse=True)
        return quantize_money(Decimal(matching_rules[0].price_per_page))

    # 2. Fall back to ShopSetting base rates + paper multiplier + duplex discount
    base = (
        Decimal(settings.color_price_per_page)
        if color_mode.lower() == "color"
        else Decimal(settings.bw_price_per_page)
    )
    if paper_size.upper() == "A3":
        base = base * Decimal(settings.a3_multiplier)
    if sides.lower() == "double" and Decimal(settings.duplex_discount_percent) > 0:
        discount_factor = Decimal("1.00") - (Decimal(settings.duplex_discount_percent) / Decimal("100.00"))
        base = base * discount_factor
    return quantize_money(max(Decimal("0.00"), base))


def calculate_quote(
    db: Session,
    shop: Shop,
    items_input: List[dict],
) -> PriceQuoteResult:
    settings: Optional[ShopSetting] = shop.settings
    if settings is None:
        settings = db.query(ShopSetting).filter(ShopSetting.shop_id == shop.id).first()
    if settings is None:
        raise ValueError("Shop pricing settings are not configured.")

    rules = (
        db.query(PricingRule)
        .filter(PricingRule.shop_id == shop.id, PricingRule.is_active.is_(True))
        .all()
    )

    priced_items: List[PricedLineItem] = []
    total_pages = 0
    bw_pages = 0
    color_pages = 0
    total_copies = 0
    estimated_price = Decimal("0.00")

    for item in items_input:
        page_count = int(item["page_count"])
        copies = int(item.get("copies", 1))
        color_mode = str(item.get("color_mode", "bw")).lower()
        sides = str(item.get("sides", "single")).lower()
        paper_size = str(item.get("paper_size", "A4")).upper()
        page_range = str(item.get("page_range", "all")).strip() or "all"
        orientation = str(item.get("orientation", "portrait")).lower()

        selected_pages = parse_page_range(page_range, page_count)
        selected_count = len(selected_pages)
        billable_pages = selected_count * copies

        unit_price = resolve_unit_price(
            settings,
            rules,
            paper_size=paper_size,
            color_mode=color_mode,
            sides=sides,
            billable_pages=billable_pages,
        )
        line_total = quantize_money(unit_price * Decimal(billable_pages))

        total_pages += billable_pages
        total_copies += copies
        if color_mode == "color":
            color_pages += billable_pages
        else:
            bw_pages += billable_pages
        estimated_price += line_total

        priced_items.append(
            PricedLineItem(
                filename=item["filename"],
                page_count=page_count,
                selected_page_count=selected_count,
                copies=copies,
                color_mode=color_mode,
                sides=sides,
                paper_size=paper_size,
                page_range=page_range,
                orientation=orientation,
                unit_price_per_page=unit_price,
                line_total=line_total,
            )
        )

    return PriceQuoteResult(
        currency=settings.currency,
        total_pages=total_pages,
        bw_pages=bw_pages,
        color_pages=color_pages,
        total_copies=total_copies,
        estimated_price=quantize_money(estimated_price),
        items=priced_items,
    )
