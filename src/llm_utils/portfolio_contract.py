"""Pure portfolio input-contract helpers shared by production and offline demo."""

from __future__ import annotations

from decimal import Decimal
from typing import Any


def _dec(value: Any) -> Decimal:
    """Convert arbitrary numeric input without introducing float error."""
    return Decimal(str(value if value is not None else 0))


def aggregate_holdings(
    holdings: list[dict[str, Any]],
    asset_info: dict[str, dict[str, str]],
) -> dict[str, Any]:
    """Build the production portfolio aggregate used in the LLM prompt."""
    rows: list[dict[str, Any]] = []
    total_val = Decimal(0)
    total_cost = Decimal(0)

    for holding in holdings:
        ticker = str(holding.get("id", "")).upper()
        quantity = _dec(holding.get("qty"))
        average_price = _dec(holding.get("avgPrice"))
        snapshot_price = holding.get("snapshotPrice")
        current_price = (
            _dec(snapshot_price) if snapshot_price is not None else average_price
        )

        current_value = quantity * current_price
        cost = quantity * average_price
        info = asset_info.get(ticker, {})
        rows.append({
            "ticker": ticker,
            "name": info.get("name") or ticker,
            "sector": info.get("sector") or "기타",
            "entry_price": average_price,
            "current_price": current_price,
            "cur_val": current_value,
            "cost": cost,
        })
        total_val += current_value
        total_cost += cost

    rows.sort(key=lambda row: row["cur_val"], reverse=True)

    def percentage(part: Decimal, whole: Decimal) -> float:
        return float(part / whole * 100) if whole > 0 else 0.0

    weights: list[dict[str, Any]] = []
    sectors: dict[str, float] = {}
    for row in rows:
        weight = percentage(row["cur_val"], total_val)
        pnl_pct = percentage(row["cur_val"] - row["cost"], row["cost"])
        weights.append({
            "ticker": row["ticker"],
            "name": row["name"],
            "sector": row["sector"],
            "entry_price": float(row["entry_price"]),
            "current_price": float(row["current_price"]),
            "weight_pct": round(weight, 1),
            "pnl_pct": round(pnl_pct, 1),
            "cur_val": float(row["cur_val"]),
            "cost": float(row["cost"]),
        })
        sectors[row["sector"]] = sectors.get(row["sector"], 0.0) + weight

    sector_list = sorted(sectors.items(), key=lambda item: item[1], reverse=True)
    gainers = sorted(
        [weight for weight in weights if weight["pnl_pct"] > 0],
        key=lambda weight: weight["pnl_pct"],
        reverse=True,
    )
    losers = sorted(
        [weight for weight in weights if weight["pnl_pct"] < 0],
        key=lambda weight: weight["pnl_pct"],
    )

    return {
        "weights": weights,
        "sector_breakdown": [
            {"sector": sector, "weight_pct": round(weight, 1)}
            for sector, weight in sector_list
        ],
        "top_gainers": gainers[:3],
        "top_losers": losers[:3],
        "top_holding": weights[0] if weights else None,
        "total_value": float(total_val),
        "total_cost": float(total_cost),
        "total_return_pct": round(
            percentage(total_val - total_cost, total_cost), 2
        ),
    }


def build_holdings_payload(
    weights: list[dict[str, Any]],
    news_by_ticker: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Combine price, allocation, P&L, and evidence under each ticker."""
    return [
        {
            "ticker": weight["ticker"],
            "name": weight["name"],
            "sector": weight["sector"],
            "entry_price": weight["entry_price"],
            "current_price": weight["current_price"],
            "weight_pct": weight["weight_pct"],
            "pnl_pct": weight["pnl_pct"],
            "news": news_by_ticker.get(weight["ticker"], {}).get("news", []),
        }
        for weight in weights
    ]
