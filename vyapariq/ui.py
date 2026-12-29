"""Look and feel: CSS, KPI cards, chart styling. No business logic here."""
from __future__ import annotations

from html import escape

import plotly.graph_objects as go
import streamlit as st

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GREY = "#9aa8a3"
SERIES = [BLUE, ORANGE, AQUA]
STATUS = {"Out of stock": ("#dc3c3d", "⛔"), "Low stock": ("#fbb315", "⚠️"), "Overstock": ("#f18a59", "📦"),
          "Healthy": ("#0aac23", "✅"), "No sales history": (GREY, "❔")}

CSS = """<style>
.block-container{padding-top:3.6rem;padding-bottom:3rem;max-width:1280px}
h1{font-size:1.8rem!important;letter-spacing:-.02em;padding-bottom:.1rem!important}
h2{font-size:1.35rem!important;letter-spacing:-.01em;padding-top:1.4rem!important}
h3{font-size:1.08rem!important}
[class*="st-key-card_"]{background:#fff;border-radius:10px}
.lead{color:#5a6965;margin:0 0 1.1rem;max-width:75ch}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:.2rem 0 1.1rem}
.kpi{background:#fff;border:1px solid #dde4e1;border-radius:10px;padding:14px 16px}
.kpi .l{color:#5a6965;font-size:.82rem}
.kpi .v{font-size:1.55rem;font-weight:650;letter-spacing:-.02em;line-height:1.35;color:#17211e;overflow-wrap:anywhere}
.kpi .d{font-size:.8rem;color:#5a6965}
.kpi .up{color:#006c10}.kpi .down{color:#b3261e}
.act{background:#fff;border:1px solid #dde4e1;border-radius:10px;padding:12px 16px;margin-bottom:0}
.act b{display:block}.act span{color:#44524e;font-size:.92rem}
.act .a{color:#5a6965;font-size:.78rem}
.ind{background:#fff;border:1px solid #dde4e1;border-radius:10px;padding:16px;height:100%;min-height:128px}
.ind.on{border:2px solid #0f5c4d;background:#eef6f3}
.ind .i{font-size:1.6rem}.ind b{display:block;margin-top:2px}.ind span{font-size:.83rem;color:#5a6965}
.side{font-size:.85rem;color:#a9bdb6;line-height:1.5}
</style>"""


def page(title: str, lead: str):
    st.title(title)
    st.html(f'<p class="lead">{escape(lead)}</p>')


def kpi_row(items: list[tuple]):
    """items: (label, value, note, direction) with direction 'up', 'down' or ''."""
    cards = ""
    for label, value, note, way in items:
        mark = {"up": "▲ ", "down": "▼ "}.get(way, "")
        cards += (f'<div class="kpi"><div class="l">{escape(label)}</div><div class="v">{escape(str(value))}</div>'
                  f'<div class="d {way}">{mark}{escape(note)}</div></div>')
    st.html(f'<div class="kpis">{cards}</div>')


def action_cards(actions: list[dict]):
    for a in actions:
        st.html(f'<div class="act"><div class="a">{escape(a["area"])}</div><b>{escape(a["title"])}</b><span>{escape(a["detail"])}</span></div>')


def style(fig: go.Figure, height=320, money: str | None = None, legend=False) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=28 if legend else 8, b=8), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#44524e", size=13), showlegend=legend, bargap=0.35,
                      legend=dict(orientation="h", y=1.12, x=0), hoverlabel=dict(bgcolor="#fff", font_color="#17211e"))
    fig.update_xaxes(showgrid=False, linecolor="#cfd8d5", automargin=True)
    fig.update_yaxes(gridcolor="#e6ecea", zeroline=False, automargin=True)
    if money:
        fig.update_yaxes(tickprefix=money, tickformat="~s")
    return fig


def hbar(labels, values, fmt: str, height=None, color=BLUE, hover=None) -> go.Figure:
    """Ranked horizontal bars, largest on top, with value labels."""
    fig = go.Figure(go.Bar(x=list(values), y=[str(x) for x in labels], orientation="h", marker=dict(color=color, cornerradius=4),
                           text=[fmt.format(v) for v in values], textposition="outside", cliponaxis=False,
                           customdata=hover, hovertemplate=("%{customdata}" if hover is not None else "%{y}: %{text}") + "<extra></extra>"))
    style(fig, height or max(150, 34 * len(labels) + 24))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(visible=False, range=[min(0, min(values, default=0)) * 1.2, max(max(values, default=1), 0.001) * 1.22])
    return fig


def chart(fig: go.Figure, key: str):
    st.plotly_chart(fig, key=key, width="stretch", config={"displayModeBar": False})
