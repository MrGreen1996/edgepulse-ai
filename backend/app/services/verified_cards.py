from __future__ import annotations

import html
import io
import statistics
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.ai_gamification import GamificationProfile
from app.models.trading import Trade
from app.models.user import User
from app.services.quant_engine import CLOSED_TRADE_STATUSES, clean_float, compute_backtest_stats

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None
    ImageDraw = None


async def build_balance_free_metrics(db: AsyncSession, user: User) -> dict[str, Any]:
    """Build R-normalized, zero-USD-balance trader metrics for cards & mentor sharing."""
    gp = (
        await db.execute(select(GamificationProfile).where(GamificationProfile.user_id == user.id))
    ).scalar_one_or_none()
    trades = list(
        (
            await db.execute(
                select(Trade)
                .options(selectinload(Trade.journal_entry))
                .where(
                    Trade.user_id == user.id,
                    Trade.status.in_(list(CLOSED_TRADE_STATUSES)),
                )
                .order_by(Trade.close_time.desc().nulls_last(), Trade.open_time.desc().nulls_last())
            )
        )
        .scalars()
        .all()
    )
    bt = compute_backtest_stats(trades)
    disc_vals = [float(t.discipline_score) for t in trades if t.discipline_score is not None]

    return {
        "username": user.username,
        "level_rank": gp.level_rank if gp else "Rookie",
        "league_tier": gp.league_tier if gp else "Bronze",
        "total_xp": gp.total_xp if gp else 0,
        "current_discipline_streak": gp.current_discipline_streak if gp else 0,
        "closed_trades": bt["total_trades"],
        "win_rate_pct": bt["win_rate_pct"],
        "expectancy_r": bt["expectancy_r"],
        "profit_factor": bt["profit_factor"],
        "total_r": bt["total_r"],
        "avg_discipline_score": clean_float(statistics.mean(disc_vals), 1) if disc_vals else None,
        "recent_trades": trades,
    }


def render_verified_card_svg(metrics: dict[str, Any]) -> str:
    """Render crisp balance-free Verified Performance Card in pure SVG."""
    username = html.escape(str(metrics.get("username") or "Trader"))
    level_rank = html.escape(str(metrics.get("level_rank") or "Rookie"))
    league_tier = html.escape(str(metrics.get("league_tier") or "Bronze"))
    disc = metrics.get("avg_discipline_score")
    disc_str = f"{disc:.1f}/100" if disc is not None else "—"
    wr = metrics.get("win_rate_pct")
    wr_str = f"{wr:.1f}%" if wr is not None else "—"
    exp = metrics.get("expectancy_r")
    exp_str = f"{exp:+.2f}R" if exp is not None else "—"
    pf = metrics.get("profit_factor")
    pf_str = f"{pf:.2f}" if pf is not None else "∞"
    tot_r = metrics.get("total_r")
    tot_r_str = f"{tot_r:+.2f}R" if tot_r is not None else "0.00R"
    streak = int(metrics.get("current_discipline_streak") or 0)
    trades_count = int(metrics.get("closed_trades") or 0)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="800" height="440" viewBox="0 0 800 440">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#090D16"/>
      <stop offset="100%" stop-color="#0F172A"/>
    </linearGradient>
    <linearGradient id="accent" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#10B981"/>
      <stop offset="100%" stop-color="#06B6D4"/>
    </linearGradient>
  </defs>
  <rect width="800" height="440" rx="24" fill="url(#bg)" stroke="#1E293B" stroke-width="2"/>
  <rect x="0" y="0" width="800" height="6" fill="url(#accent)"/>
  <text x="40" y="56" fill="#06B6D4" font-family="Inter, Arial, sans-serif" font-size="14" font-weight="700" letter-spacing="2">EDGEPULSE AI • VERIFIED TELEMETRY CARD</text>
  <text x="40" y="96" fill="#F8FAFC" font-family="Inter, Arial, sans-serif" font-size="30" font-weight="700">{username}</text>
  <rect x="570" y="54" width="190" height="38" rx="19" fill="#10B981" fill-opacity="0.16" stroke="#10B981"/>
  <text x="665" y="79" text-anchor="middle" fill="#34D399" font-family="Inter, Arial, sans-serif" font-size="14" font-weight="700">{level_rank} • {league_tier}</text>

  <rect x="40" y="132" width="228" height="118" rx="16" fill="#111827" stroke="#1E293B"/>
  <text x="60" y="164" fill="#94A3B8" font-family="Inter, Arial, sans-serif" font-size="13">DISCIPLINE SCORE</text>
  <text x="60" y="216" fill="#10B981" font-family="JetBrains Mono, monospace" font-size="32" font-weight="700">{disc_str}</text>

  <rect x="286" y="132" width="228" height="118" rx="16" fill="#111827" stroke="#1E293B"/>
  <text x="306" y="164" fill="#94A3B8" font-family="Inter, Arial, sans-serif" font-size="13">CUMULATIVE R-MULTIPLE</text>
  <text x="306" y="216" fill="#06B6D4" font-family="JetBrains Mono, monospace" font-size="32" font-weight="700">{tot_r_str}</text>

  <rect x="532" y="132" width="228" height="118" rx="16" fill="#111827" stroke="#1E293B"/>
  <text x="552" y="164" fill="#94A3B8" font-family="Inter, Arial, sans-serif" font-size="13">EXPECTANCY / TRADE</text>
  <text x="552" y="216" fill="#F8FAFC" font-family="JetBrains Mono, monospace" font-size="32" font-weight="700">{exp_str}</text>

  <rect x="40" y="270" width="170" height="96" rx="14" fill="#111827" stroke="#1E293B"/>
  <text x="56" y="298" fill="#94A3B8" font-family="Inter, Arial, sans-serif" font-size="12">WIN RATE</text>
  <text x="56" y="340" fill="#F8FAFC" font-family="JetBrains Mono, monospace" font-size="24" font-weight="700">{wr_str}</text>

  <rect x="223" y="270" width="170" height="96" rx="14" fill="#111827" stroke="#1E293B"/>
  <text x="239" y="298" fill="#94A3B8" font-family="Inter, Arial, sans-serif" font-size="12">PROFIT FACTOR</text>
  <text x="239" y="340" fill="#F8FAFC" font-family="JetBrains Mono, monospace" font-size="24" font-weight="700">{pf_str}</text>

  <rect x="406" y="270" width="170" height="96" rx="14" fill="#111827" stroke="#1E293B"/>
  <text x="422" y="298" fill="#94A3B8" font-family="Inter, Arial, sans-serif" font-size="12">DISCIPLINE STREAK</text>
  <text x="422" y="340" fill="#F59E0B" font-family="JetBrains Mono, monospace" font-size="24" font-weight="700">{streak}</text>

  <rect x="589" y="270" width="171" height="96" rx="14" fill="#111827" stroke="#1E293B"/>
  <text x="605" y="298" fill="#94A3B8" font-family="Inter, Arial, sans-serif" font-size="12">VERIFIED TRADES</text>
  <text x="605" y="340" fill="#F8FAFC" font-family="JetBrains Mono, monospace" font-size="24" font-weight="700">{trades_count}</text>

  <text x="40" y="408" fill="#64748B" font-family="Inter, Arial, sans-serif" font-size="12">BALANCE-FREE BROKER EXECUTION AUDIT • {ts}</text>
  <text x="760" y="408" text-anchor="end" fill="#10B981" font-family="JetBrains Mono, monospace" font-size="12">journal.samogroup.company</text>
</svg>"""


def render_verified_card_png(metrics: dict[str, Any]) -> bytes:
    """Render institutional dark-mode PNG card using lightweight Pillow (zero heavy libs)."""
    if Image is None or ImageDraw is None:
        return render_verified_card_svg(metrics).encode("utf-8")

    img = Image.new("RGB", (800, 440), color=(9, 13, 22))
    draw = ImageDraw.Draw(img)

    draw.rectangle([(0, 0), (800, 6)], fill=(16, 185, 129))
    draw.rounded_rectangle([(12, 12), (788, 428)], radius=20, outline=(30, 41, 59), width=2)

    username = str(metrics.get("username") or "Trader")
    level_rank = str(metrics.get("level_rank") or "Rookie")
    league_tier = str(metrics.get("league_tier") or "Bronze")
    disc = metrics.get("avg_discipline_score")
    disc_str = f"{disc:.1f}/100" if disc is not None else "-"
    tot_r = metrics.get("total_r") or 0.0
    exp = metrics.get("expectancy_r")
    exp_str = f"{exp:+.2f}R" if exp is not None else "-"
    wr = metrics.get("win_rate_pct")
    wr_str = f"{wr:.1f}%" if wr is not None else "-"
    pf = metrics.get("profit_factor")
    pf_str = f"{pf:.2f}" if pf is not None else "INF"
    streak = int(metrics.get("current_discipline_streak") or 0)
    trades_count = int(metrics.get("closed_trades") or 0)

    draw.text((40, 36), "EDGEPULSE AI - VERIFIED PERFORMANCE CARD", fill=(6, 182, 212))
    draw.text((40, 68), f"{username}   [{level_rank} | {league_tier}]", fill=(248, 250, 252))

    cards = [
        (40, 125, 268, 240, "DISCIPLINE SCORE", disc_str, (16, 185, 129)),
        (286, 125, 514, 240, "TOTAL R-MULTIPLE", f"{tot_r:+.2f}R", (6, 182, 212)),
        (532, 125, 760, 240, "EXPECTANCY", exp_str, (248, 250, 252)),
        (40, 260, 210, 360, "WIN RATE", wr_str, (248, 250, 252)),
        (223, 260, 393, 360, "PROFIT FACTOR", pf_str, (248, 250, 252)),
        (406, 260, 576, 360, "STREAK", str(streak), (245, 158, 11)),
        (589, 260, 760, 360, "TRADES", str(trades_count), (248, 250, 252)),
    ]
    for x1, y1, x2, y2, lbl, val, clr in cards:
        draw.rounded_rectangle([(x1, y1), (x2, y2)], radius=14, fill=(17, 24, 39), outline=(30, 41, 59))
        draw.text((x1 + 16, y1 + 18), lbl, fill=(148, 163, 184))
        draw.text((x1 + 16, y1 + 52), val, fill=clr)

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    draw.text((40, 396), f"BALANCE-FREE BROKER EXECUTION AUDIT | {ts}", fill=(100, 116, 139))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
