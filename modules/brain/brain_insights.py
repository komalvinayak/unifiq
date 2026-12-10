# ── brain_insights.py ────────────────────────────────────────────────
# Mufakkir — Pattern Intelligence tab.
# Shows thinking patterns: active days/times, top keywords,
# category distribution, weekly AI summary.
# All times in IST.
# ─────────────────────────────────────────────────────────────────────

import datetime
import re
from collections import Counter
import streamlit as st
import plotly.graph_objects as go
from ai.gemini_client import generate
from utils.date_utils import now_ist
from config.settings import BRAIN_CATEGORIES

CAT_EMOJI = {
    "Work": "💼", "Learning": "📚", "Personal": "🌱",
    "Technical": "💻", "Career": "🎯",
}
CAT_ICON = {
    "Work":      "fa-briefcase",
    "Learning":  "fa-book-open",
    "Personal":  "fa-seedling",
    "Technical": "fa-code",
    "Career":    "fa-bullseye",
}
_CAT_COLOR = {
    "Work": "#4F46E5", "Learning": "#16A34A", "Personal": "#D97706",
    "Technical": "#7C3AED", "Career": "#DC2626",
}
_STOPWORDS = {
    "the","a","an","is","in","of","to","and","or","for","with","it","this","that",
    "are","was","be","as","at","by","from","on","not","we","you","have","has","i",
    "my","our","your","their","its","can","do","did","will","would","should","could",
    "may","might","which","who","when","where","what","how","s","t","re","ve","ll",
    "d","m","also","about","more","just","like","there","than","then","so","very",
    "some","all","been","had","they","but","if","up","out","one","get","time",
}


def _parse_date(raw: str):
    for fmt in ("%d %b %Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(str(raw).strip(), fmt)
        except Exception:
            continue
    return None


def _parse_time_hour(raw: str) -> int | None:
    for fmt in ("%I:%M %p", "%H:%M:%S", "%H:%M"):
        try:
            return datetime.datetime.strptime(str(raw).strip(), fmt).hour
        except Exception:
            continue
    return None


def _get_week_notes(notes: list) -> list:
    now = now_ist()
    week_ago = (now - datetime.timedelta(days=7)).date()
    result = []
    for n in notes:
        d = _parse_date(n.get("date", "") or n.get("created_time", ""))
        if d and d.date() >= week_ago:
            result.append(n)
    return result


def _show_heatmap(all_notes: list):
    st.markdown("**🗓️ Thought Frequency Heatmap**")
    st.caption("Your note-taking activity over the last 12 months.")

    now = now_ist()
    today = now.date()
    cutoff = (now - datetime.timedelta(days=365)).date()

    date_counts: Counter = Counter()
    date_cats: dict = {}

    for n in all_notes:
        d = _parse_date(n.get("date", "") or n.get("created_time", ""))
        if d and d.date() >= cutoff:
            ds = d.date().isoformat()
            date_counts[ds] += 1
            cat = n.get("category", "Personal")
            if ds not in date_cats:
                date_cats[ds] = Counter()
            date_cats[ds][cat] += 1

    unique_days = len(date_counts)
    if unique_days < 7:
        st.info("Keep adding thoughts — your activity map is building.")
        return

    # Align grid start to Monday of the cutoff week
    start = cutoff - datetime.timedelta(days=cutoff.weekday())
    end_week = today + datetime.timedelta(days=(6 - today.weekday()))
    total_days = (end_week - start).days + 1
    total_weeks = (total_days + 6) // 7

    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    z_raw = [[0] * total_weeks for _ in range(7)]
    text_grid = [[""] * total_weeks for _ in range(7)]

    for i in range(total_days):
        d = start + datetime.timedelta(days=i)
        wk = i // 7
        dy = d.weekday()
        if wk >= total_weeks:
            break
        ds = d.isoformat()
        count = date_counts.get(ds, 0)
        z_raw[dy][wk] = count
        top_cat = ""
        if ds in date_cats:
            top_cat = date_cats[ds].most_common(1)[0][0]
        hover = f"{d.strftime('%d %b %Y')}<br>{count} note{'s' if count != 1 else ''}"
        if top_cat:
            hover += f"<br>Top: {top_cat}"
        text_grid[dy][wk] = hover

    def _bucket(v):
        if v == 0: return 0
        if v <= 2: return 1
        if v <= 5: return 2
        return 3

    z_mapped = [[_bucket(v) for v in row] for row in z_raw]
    colorscale = [[0.0, "#EBEDF0"], [0.33, "#C7D2FE"], [0.66, "#818CF8"], [1.0, "#4F46E5"]]

    prev_month = None
    x_labels = []
    for w in range(total_weeks):
        ws = start + datetime.timedelta(weeks=w)
        if ws.month != prev_month:
            x_labels.append(ws.strftime("%b"))
            prev_month = ws.month
        else:
            x_labels.append("")

    fig = go.Figure(go.Heatmap(
        z=z_mapped, x=x_labels, y=day_names,
        text=text_grid, hovertemplate="%{text}<extra></extra>",
        colorscale=colorscale, showscale=False,
        xgap=2, ygap=2, zmin=0, zmax=3,
    ))
    fig.update_layout(
        height=180, margin=dict(l=40, r=10, t=10, b=30),
        paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
        yaxis=dict(autorange="reversed", tickfont=dict(size=11), gridcolor="rgba(0,0,0,0)"),
        xaxis=dict(tickfont=dict(size=10), tickangle=0, gridcolor="rgba(0,0,0,0)", side="top"),
    )
    st.plotly_chart(fig, use_container_width=True)

    # ── Stats ────────────────────────────────────────────────────────
    all_dates_sorted = sorted(date_counts.keys())

    # Current streak (from today or yesterday)
    current_streak = 0
    check = today if today.isoformat() in date_counts else today - datetime.timedelta(days=1)
    if check.isoformat() in date_counts:
        while check.isoformat() in date_counts:
            current_streak += 1
            check -= datetime.timedelta(days=1)

    # Longest streak
    longest_streak = 0
    longest_start = longest_end = None
    if all_dates_sorted:
        cur = 1
        cur_start_d = datetime.date.fromisoformat(all_dates_sorted[0])
        for i in range(1, len(all_dates_sorted)):
            prev_d = datetime.date.fromisoformat(all_dates_sorted[i - 1])
            curr_d = datetime.date.fromisoformat(all_dates_sorted[i])
            if (curr_d - prev_d).days == 1:
                cur += 1
            else:
                if cur > longest_streak:
                    longest_streak = cur
                    longest_start = cur_start_d
                    longest_end = prev_d
                cur = 1
                cur_start_d = curr_d
        if cur > longest_streak:
            longest_streak = cur
            longest_start = cur_start_d
            longest_end = datetime.date.fromisoformat(all_dates_sorted[-1])

    # Day-of-week note totals
    dow_totals: Counter = Counter()
    for ds, cnt in date_counts.items():
        d = datetime.date.fromisoformat(ds)
        dow_totals[d.strftime("%A")] += cnt

    total_note_count = len(all_notes)
    days_with_notes = len(date_counts)
    daily_avg = total_note_count / max(1, days_with_notes)

    stat_cols = st.columns(4)
    stat_cols[0].metric("Total Notes", total_note_count)

    if unique_days >= 7:
        if current_streak >= 7:
            s_start = today - datetime.timedelta(days=current_streak - 1)
            stat_cols[1].metric("Current Streak", f"{current_streak} days",
                                f"{s_start.strftime('%d %b')} – {today.strftime('%d %b')}")
        else:
            stat_cols[1].metric("Current Streak",
                                f"{current_streak} day{'s' if current_streak != 1 else ''}")

        if longest_streak >= 7 and longest_start and longest_end:
            stat_cols[2].metric("Longest Streak", f"{longest_streak} days",
                                f"{longest_start.strftime('%d %b')} – {longest_end.strftime('%d %b')}")

        if dow_totals:
            top_day, top_day_total = dow_totals.most_common(1)[0]
            day_occ = sum(1 for ds in date_counts
                          if datetime.date.fromisoformat(ds).strftime("%A") == top_day)
            day_avg_n = top_day_total / max(1, day_occ)
            if daily_avg > 0 and day_avg_n >= 2 * daily_avg:
                stat_cols[3].metric("Most Active Day", top_day,
                                    f"avg {day_avg_n:.1f} vs {daily_avg:.1f} overall")

    with st.expander("How is this calculated?"):
        st.markdown("""
**Heatmap**: Each cell = one day. Color = notes saved that day (white → light blue → indigo = more notes).
**Current streak**: Consecutive days ending today (or yesterday if you haven't saved yet today).
**Longest streak**: The longest run of consecutive days with at least one note.
**Most active day**: Only shown when that day averages 2× the overall daily average.
""")


_MOOD_EMOJI_MAP = {
    "Curious": "🔍", "Anxious": "😟", "Excited": "🔥",
    "Confused": "😕", "Motivated": "💪", "Neutral": "⚪",
}
_MOOD_COLORS = {
    "Curious": "#6366F1", "Anxious": "#F59E0B", "Excited": "#EF4444",
    "Confused": "#8B5CF6", "Motivated": "#10B981",
}


def _show_mood_trends(all_notes: list):
    st.markdown("**🎭 Mood Trends**")
    st.caption("How you feel when you write — detected from your words at save time.")

    if len(all_notes) < 10:
        st.info("Add at least 10 notes to see your mood patterns.")
        return

    mood_counts: Counter = Counter()
    days_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    mood_by_day: dict = {d: Counter() for d in days_order}

    for n in all_notes:
        mood = n.get("mood", "") or "Neutral"
        if mood not in _MOOD_EMOJI_MAP:
            mood = "Neutral"
        mood_counts[mood] += 1
        dow = n.get("day_of_week", "")
        if not dow:
            d = _parse_date(n.get("date", "") or n.get("created_time", ""))
            if d:
                dow = d.strftime("%A")
        if dow in mood_by_day:
            mood_by_day[dow][mood] += 1

    non_neutral = {m: c for m, c in mood_counts.items() if m != "Neutral" and c > 0}
    if not non_neutral:
        # All notes are Neutral (older notes saved before mood tracking)
        st.info(
            "Mood tracking started recently — notes saved before this feature "
            "show as Neutral. Keep adding new thoughts to see your mood patterns grow."
        )
        # Still show a Neutral-only bar so the UI isn't empty
        moods = ["Neutral"]
        counts = [mood_counts.get("Neutral", 0)]
        colors = ["#D1D5DB"]
    else:
        moods = list(non_neutral.keys())
        counts = [non_neutral[m] for m in moods]
        colors = [_MOOD_COLORS.get(m, "#6B7280") for m in moods]

    col1, col2 = st.columns(2)
    with col1:
        fig1 = go.Figure(go.Bar(
            x=[f"{_MOOD_EMOJI_MAP.get(m, '')} {m}" for m in moods],
            y=counts,
            marker_color=colors,
            text=counts, textposition="outside",
        ))
        fig1.update_layout(
            title="Mood Frequency", height=280,
            margin=dict(l=20, r=20, t=40, b=20),
            paper_bgcolor="white", plot_bgcolor="white", showlegend=False,
            yaxis=dict(gridcolor="#F3F4F6"),
            xaxis=dict(tickfont=dict(size=11)),
        )
        st.plotly_chart(fig1, use_container_width=True)

    with col2:
        day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        traces = []
        for mood, color in _MOOD_COLORS.items():
            vals = [mood_by_day[d].get(mood, 0) for d in days_order]
            if any(v > 0 for v in vals):
                traces.append(go.Bar(
                    name=f"{_MOOD_EMOJI_MAP.get(mood, '')} {mood}",
                    x=day_labels, y=vals, marker_color=color,
                ))
        if traces:
            fig2 = go.Figure(data=traces)
            fig2.update_layout(
                title="Mood by Day", barmode="stack", height=280,
                margin=dict(l=20, r=20, t=40, b=20),
                paper_bgcolor="white", plot_bgcolor="white",
                yaxis=dict(gridcolor="#F3F4F6"),
                legend=dict(font=dict(size=10)),
            )
            st.plotly_chart(fig2, use_container_width=True)

    # Gemini insight only when one mood is 3× more common than the second
    top_moods = sorted(non_neutral.items(), key=lambda x: x[1], reverse=True)
    if len(top_moods) >= 2 and top_moods[0][1] >= 3 * top_moods[1][1]:
        if "mood_insight" not in st.session_state:
            with st.spinner("Generating mood insight…"):
                mb_day_str = {d: dict(mood_by_day[d]) for d in days_order if mood_by_day[d]}
                prompt = f"""Based on this mood frequency data, give ONE specific insight.
Only state something if the pattern is clear and significant.
If no clear pattern exists, return exactly: "No strong pattern detected yet."
Do not mention note content. Maximum 2 sentences.

Mood counts: {dict(non_neutral)}
Mood by day: {mb_day_str}
Total notes analyzed: {len(all_notes)}
"""
                st.session_state["mood_insight"] = generate(prompt)
        insight = st.session_state.get("mood_insight", "")
        if insight:
            st.markdown(
                f'<div style="background:#F0F0FF;border:1px solid #C7D2FE;border-radius:10px;'
                f'padding:14px 16px;font-size:0.9rem;color:#1E1E2E;margin:10px 0;">'
                f'<i class="fas fa-robot" style="color:#8B5CF6;margin-right:6px;"></i>{insight}</div>',
                unsafe_allow_html=True
            )

    st.caption(
        f"Based on {len(all_notes)} notes · "
        f"Last updated {now_ist().strftime('%d %b %Y, %I:%M %p')} IST"
    )
    with st.expander("How is this calculated?"):
        st.markdown("""
**Mood detection**: When you save a note, Mufakkir asks Gemini to detect the emotional tone from your words alone.
**Neutral notes**: Factual notes or notes under 5 words are marked Neutral and excluded from these charts.
**Day breakdown**: Shows which moods appear on which days of the week.
**AI insight**: Only generated when one mood is 3× more common than the second — otherwise the pattern isn't strong enough.
""")


_BLIND_SPOT_AREAS = ["Health", "Relationships", "Finance", "Creativity",
                     "Rest", "Career", "Learning", "Personal Growth"]

_BLIND_SPOT_KEYWORDS = {
    "Health": ["health", "exercise", "workout", "gym", "sick", "doctor", "medicine",
               "sleep", "diet", "weight", "fitness", "run", "walk", "yoga", "eat", "food", "body"],
    "Relationships": ["friend", "family", "parents", "partner", "husband", "wife",
                      "relationship", "marriage", "dating", "social", "people", "meet", "love", "brother", "sister"],
    "Finance": ["money", "salary", "income", "expense", "budget", "invest", "save",
                "debt", "loan", "rent", "bank", "savings", "cost", "pay", "spend", "rupee", "rupees"],
    "Creativity": ["creative", "art", "music", "write", "design", "draw", "paint",
                   "build", "craft", "project", "hobby", "make", "create", "idea", "poetry", "poem"],
    "Rest": ["rest", "relax", "tired", "break", "vacation", "holiday", "weekend",
             "leisure", "recharge", "burnout", "stress", "nap", "chill"],
    "Career": ["career", "job", "work", "promotion", "interview", "resume", "apply",
               "company", "office", "boss", "colleague", "manager", "business", "internship"],
    "Learning": ["learn", "study", "course", "book", "read", "education", "skill",
                 "knowledge", "understand", "practice", "research", "university", "school", "class", "lecture"],
    "Personal Growth": ["grow", "improve", "goal", "habit", "mindset", "reflect",
                        "journal", "self", "change", "discipline", "confidence", "purpose", "motivat"],
}


def _count_blind_spot_mentions(all_notes: list) -> dict:
    """Count notes that mention each life area using keyword matching."""
    counts = {area: 0 for area in _BLIND_SPOT_AREAS}
    for note in all_notes:
        text = note.get("content", "").lower()
        for area, keywords in _BLIND_SPOT_KEYWORDS.items():
            if any(kw in text for kw in keywords):
                counts[area] += 1
    return counts


def _show_blind_spot(all_notes: list):
    st.markdown("**🔭 Blind Spot Detector**")
    st.caption("Which parts of life dominate your thinking — and which are absent?")

    if len(all_notes) < 10:
        st.info(f"Add at least 10 notes for blind spot analysis ({len(all_notes)} so far).")
        return

    if st.button("🔄 Refresh Analysis", key="blind_spot_refresh"):
        st.session_state.pop("blind_spot_data", None)
        st.session_state.pop("blind_spot_insight", None)

    # Date range label
    all_date_objs = []
    for n in all_notes:
        d = _parse_date(n.get("date", "") or n.get("created_time", ""))
        if d:
            all_date_objs.append(d.date())
    date_range = "—"
    if all_date_objs:
        date_range = (
            f"{min(all_date_objs).strftime('%d %b %Y')} – "
            f"{max(all_date_objs).strftime('%d %b %Y')}"
        )

    if "blind_spot_data" not in st.session_state:
        topic_counts = _count_blind_spot_mentions(all_notes)
        st.session_state["blind_spot_data"] = topic_counts

    topic_counts = st.session_state.get("blind_spot_data", {})
    if not topic_counts:
        return

    frequent = {a: c for a, c in topic_counts.items() if c > 3}
    rare = {a: c for a, c in topic_counts.items() if c == 0}

    col_f, col_r = st.columns(2)
    with col_f:
        st.markdown("**You think a lot about:**")
        if frequent:
            for area, cnt in sorted(frequent.items(), key=lambda x: x[1], reverse=True):
                st.markdown(
                    f'<div style="margin:5px 0;padding:8px 12px;background:#DCFCE7;border-radius:8px;'
                    f'display:flex;justify-content:space-between;align-items:center;">'
                    f'<span style="font-weight:600;color:#15803D;">{area}</span>'
                    f'<span style="color:#16A34A;font-size:0.85rem;">{cnt} notes</span></div>',
                    unsafe_allow_html=True
                )
        else:
            st.caption("No area mentioned in 4+ notes yet.")

    with col_r:
        st.markdown("**Rarely on your mind:**")
        if rare:
            for area in sorted(rare.keys()):
                st.markdown(
                    f'<div style="margin:5px 0;padding:8px 12px;background:#FEF3C7;border-radius:8px;'
                    f'display:flex;justify-content:space-between;align-items:center;">'
                    f'<span style="font-weight:600;color:#B45309;">{area}</span>'
                    f'<span style="color:#D97706;font-size:0.85rem;">0 notes</span></div>',
                    unsafe_allow_html=True
                )
        else:
            st.caption("All life areas appear in your notes.")

    # Compute a simple template observation — no AI call needed
    if "blind_spot_insight" not in st.session_state:
        sorted_areas = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)
        top = [(a, c) for a, c in sorted_areas if c > 0]
        absent = [a for a, c in sorted_areas if c == 0]
        if top and absent:
            msg = (f"Your notes focus most on **{top[0][0]}** ({top[0][1]} notes). "
                   f"**{', '.join(absent[:3])}** {'are' if len(absent) > 1 else 'is'} "
                   f"completely absent — worth reflecting on?")
        elif top:
            msg = f"Your notes touch all 8 life areas. **{top[0][0]}** leads with {top[0][1]} notes."
        else:
            msg = "No life area keywords detected yet — keep adding notes."
        st.session_state["blind_spot_insight"] = msg

    insight = st.session_state.get("blind_spot_insight", "")
    if insight:
        st.info(insight)

    st.caption(
        f"Based on {len(all_notes)} notes from {date_range} · "
        f"Last updated {now_ist().strftime('%d %b %Y, %I:%M %p')} IST"
    )
    with st.expander("How is this calculated?"):
        st.markdown("""
**Life area counting**: Each note is scanned for keywords linked to 8 life areas (Health, Relationships, Finance, Creativity, Rest, Career, Learning, Personal Growth). A note counts for an area if it contains any matching keyword.
**Frequent (4+ notes)**: Areas that appear in more than 3 of your notes.
**Rarely on your mind (0 notes)**: Areas with zero keyword matches across all your notes.
**Observation**: Auto-generated from the keyword counts — which area leads, which are absent.
""")


def show_insights(all_notes: list):
    st.subheader("Pattern Intelligence")
    st.caption("Understand your thinking patterns — when, what, and how often.")

    if not all_notes:
        st.info("Add some notes first to see your thinking patterns.")
        return

    # ── QUICK STATS ROW ──────────────────────────────────────────────
    total = len(all_notes)
    week_notes = _get_week_notes(all_notes)
    cat_counts = Counter(n.get("category", "Personal") for n in all_notes)
    top_cat = cat_counts.most_common(1)[0][0] if cat_counts else "—"

    st.markdown(f"""
<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:4px;">
  <div style="background:linear-gradient(135deg,#4F46E5,#818CF8);border-radius:12px;padding:14px 16px;color:white;">
    <div style="font-size:1.9rem;font-weight:800;line-height:1;">{total}</div>
    <div style="font-size:0.75rem;opacity:0.9;margin-top:4px;font-weight:600;">Total Notes</div>
  </div>
  <div style="background:linear-gradient(135deg,#059669,#34D399);border-radius:12px;padding:14px 16px;color:white;">
    <div style="font-size:1.9rem;font-weight:800;line-height:1;">{len(week_notes)}</div>
    <div style="font-size:0.75rem;opacity:0.9;margin-top:4px;font-weight:600;">This Week</div>
  </div>
  <div style="background:linear-gradient(135deg,#D97706,#FBBF24);border-radius:12px;padding:14px 16px;color:white;overflow:hidden;">
    <div style="font-size:1.1rem;font-weight:800;line-height:1.1;"><i class="fas {CAT_ICON.get(top_cat,'fa-pen')}" style="margin-right:5px;"></i>{top_cat}</div>
    <div style="font-size:0.75rem;opacity:0.9;margin-top:4px;font-weight:600;">Top Category</div>
  </div>
  <div style="background:linear-gradient(135deg,#7C3AED,#A78BFA);border-radius:12px;padding:14px 16px;color:white;">
    <div style="font-size:1.9rem;font-weight:800;line-height:1;">{len(cat_counts)}</div>
    <div style="font-size:0.75rem;opacity:0.9;margin-top:4px;font-weight:600;">Categories Used</div>
  </div>
</div>
""", unsafe_allow_html=True)

    st.divider()

    col_left, col_right = st.columns(2)

    # ── MOST ACTIVE DAY OF WEEK ───────────────────────────────────────
    with col_left:
        st.markdown('<div style="font-weight:700;color:#1E1E2E;font-size:0.9rem;margin-bottom:2px;"><i class="fas fa-calendar-days" style="color:#FF7043;margin-right:6px;"></i>Most Active Thinking Day</div>', unsafe_allow_html=True)
        day_counts = Counter()
        for n in all_notes:
            dow = n.get("day_of_week", "")
            if dow:
                day_counts[dow] += 1
            else:
                d = _parse_date(n.get("date", "") or n.get("created_time", ""))
                if d:
                    day_counts[d.strftime("%A")] += 1

        if day_counts:
            _days_full = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
            _day_abbr  = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
            _day_vals  = [day_counts.get(d, 0) for d in _days_full]
            _max_dv    = max(_day_vals) if max(_day_vals) > 0 else 1
            _day_colors = [
                "#4F46E5" if v == _max_dv and v > 0
                else "#818CF8" if v > _max_dv * 0.6
                else "#C7D2FE" if v > 0
                else "#F3F4F6"
                for v in _day_vals
            ]
            _dfig = go.Figure(go.Bar(
                y=_day_abbr[::-1], x=_day_vals[::-1],
                orientation='h',
                marker=dict(color=_day_colors[::-1], line=dict(width=0)),
                text=[str(v) if v > 0 else "" for v in _day_vals[::-1]],
                textposition='outside',
                textfont=dict(size=11, color='#374151'),
                hovertemplate='%{y}: %{x} notes<extra></extra>',
            ))
            _dfig.update_layout(
                height=230, margin=dict(l=0, r=45, t=4, b=4),
                paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                xaxis=dict(showgrid=False, showticklabels=False, zeroline=False, range=[0, _max_dv * 1.5]),
                yaxis=dict(tickfont=dict(size=12, color='#374151'), gridcolor='rgba(0,0,0,0)'),
                bargap=0.3, showlegend=False,
            )
            st.plotly_chart(_dfig, use_container_width=True)
        else:
            st.caption("Not enough data yet.")

    # ── MOST ACTIVE TIME OF DAY ───────────────────────────────────────
    with col_right:
        st.markdown('<div style="font-weight:700;color:#1E1E2E;font-size:0.9rem;margin-bottom:2px;"><i class="fas fa-clock" style="color:#FF7043;margin-right:6px;"></i>Most Active Thinking Time (IST)</div>', unsafe_allow_html=True)
        hour_counts = Counter()
        for n in all_notes:
            h = _parse_time_hour(n.get("time", "") or n.get("created_time", ""))
            if h is not None:
                hour_counts[h] += 1

        if hour_counts:
            _time_blocks = [
                ("Morning",   sum(hour_counts.get(h, 0) for h in range(6, 12)),  "#F59E0B"),
                ("Afternoon", sum(hour_counts.get(h, 0) for h in range(12, 17)), "#F97316"),
                ("Evening",   sum(hour_counts.get(h, 0) for h in range(17, 21)), "#8B5CF6"),
                ("Night",     sum(hour_counts.get(h, 0) for h in list(range(21, 24)) + list(range(0, 6))), "#1E40AF"),
            ]
            _tb_labels = [b[0] for b in _time_blocks]
            _tb_vals   = [b[1] for b in _time_blocks]
            _tb_colors = [b[2] for b in _time_blocks]
            _max_tb = max(_tb_vals) if max(_tb_vals) > 0 else 1
            _top_tb = _tb_vals.index(max(_tb_vals)) if any(v > 0 for v in _tb_vals) else -1
            _tb_final_colors = [c if i == _top_tb else f"{c}70" for i, c in enumerate(_tb_colors)]

            _tfig = go.Figure(go.Bar(
                y=_tb_labels[::-1], x=_tb_vals[::-1],
                orientation='h',
                marker=dict(color=_tb_final_colors[::-1], line=dict(width=0)),
                text=[str(v) if v > 0 else "" for v in _tb_vals[::-1]],
                textposition='outside',
                textfont=dict(size=11, color='#374151'),
                hovertemplate='%{y}: %{x} notes<extra></extra>',
            ))
            _tfig.update_layout(
                height=190, margin=dict(l=0, r=45, t=4, b=4),
                paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                xaxis=dict(showgrid=False, showticklabels=False, zeroline=False, range=[0, _max_tb * 1.5]),
                yaxis=dict(tickfont=dict(size=11, color='#374151'), gridcolor='rgba(0,0,0,0)'),
                bargap=0.35, showlegend=False,
            )
            st.plotly_chart(_tfig, use_container_width=True)
        else:
            st.caption("Not enough time data yet.")

    st.divider()

    col_kw, col_cat = st.columns(2)

    # ── TOP KEYWORDS ──────────────────────────────────────────────────
    with col_kw:
        st.markdown('<div style="font-weight:700;color:#1E1E2E;font-size:0.9rem;margin-bottom:2px;">🔑 Top Keywords</div>', unsafe_allow_html=True)
        word_counts = Counter()
        for n in all_notes:
            words = re.findall(r"\b[a-zA-Z]{3,}\b", n.get("content", "").lower())
            word_counts.update(w for w in words if w not in _STOPWORDS)

        top_words = word_counts.most_common(10)
        if top_words:
            _kw_words  = [w.capitalize() for w, _ in top_words][::-1]
            _kw_counts = [c for _, c in top_words][::-1]
            _max_kw    = max(_kw_counts) if _kw_counts else 1
            _kw_colors = [
                f"rgba(79,70,229,{0.25 + 0.75 * c / _max_kw:.2f})"
                for c in _kw_counts
            ]
            _kwfig = go.Figure(go.Bar(
                y=_kw_words, x=_kw_counts,
                orientation='h',
                marker=dict(color=_kw_colors, line=dict(width=0)),
                text=[f"{c}×" for c in _kw_counts],
                textposition='outside',
                textfont=dict(size=10, color='#374151'),
                hovertemplate='%{y}: %{x} mentions<extra></extra>',
            ))
            _kwfig.update_layout(
                height=320, margin=dict(l=10, r=55, t=4, b=4),
                paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                xaxis=dict(showgrid=False, showticklabels=False, zeroline=False, range=[0, _max_kw * 1.55]),
                yaxis=dict(tickfont=dict(size=11, color='#374151'), gridcolor='rgba(0,0,0,0)'),
                bargap=0.25, showlegend=False,
            )
            st.plotly_chart(_kwfig, use_container_width=True)
        else:
            st.caption("Not enough data yet.")

    # ── CATEGORY DISTRIBUTION (DONUT) ────────────────────────────────
    with col_cat:
        st.markdown('<div style="font-weight:700;color:#1E1E2E;font-size:0.9rem;margin-bottom:2px;"><i class="fas fa-chart-pie" style="color:#FF7043;margin-right:6px;"></i>Category Distribution</div>', unsafe_allow_html=True)
        if cat_counts:
            _total_cats  = sum(cat_counts.values())
            _cats_active = [c for c in BRAIN_CATEGORIES if cat_counts.get(c, 0) > 0]
            _cat_vals    = [cat_counts.get(c, 0) for c in _cats_active]
            _cat_colors  = [_CAT_COLOR.get(c, "#6B7280") for c in _cats_active]
            _cat_labels  = list(_cats_active)

            _catfig = go.Figure(go.Pie(
                labels=_cat_labels, values=_cat_vals,
                hole=0.58,
                marker=dict(colors=_cat_colors, line=dict(color='white', width=2)),
                textinfo='percent',
                textfont=dict(size=11),
                hovertemplate='%{label}: %{value} notes (%{percent})<extra></extra>',
                direction='clockwise', sort=True,
            ))
            _catfig.add_annotation(
                text=f"<b>{_total_cats}</b><br>notes",
                x=0.5, y=0.5, showarrow=False,
                font=dict(size=16, color='#1E1E2E'),
                align='center',
            )
            _catfig.update_layout(
                height=320, margin=dict(l=0, r=0, t=4, b=0),
                paper_bgcolor='rgba(0,0,0,0)',
                legend=dict(font=dict(size=11), orientation='v', x=1.0, y=0.5),
                showlegend=True,
            )
            st.plotly_chart(_catfig, use_container_width=True)

    st.divider()

    # ── TIMELINE VIEW ─────────────────────────────────────────────────
    st.markdown("**Timeline View**")
    tl_filter = st.selectbox(
        "Show", ["This Week", "This Month", "All Time"],
        key="insights_timeline_filter",
        label_visibility="visible",
    )

    now = now_ist()
    if tl_filter == "This Week":
        cutoff = (now - datetime.timedelta(days=7)).date()
    elif tl_filter == "This Month":
        cutoff = (now - datetime.timedelta(days=30)).date()
    else:
        cutoff = None

    tl_notes = []
    for n in all_notes:
        d = _parse_date(n.get("date", "") or n.get("created_time", ""))
        if cutoff is None or (d and d.date() >= cutoff):
            tl_notes.append((d, n))

    tl_notes.sort(key=lambda x: x[0] or datetime.datetime.min, reverse=True)

    if not tl_notes:
        st.info("No notes in this period.")
    else:
        for d, n in tl_notes[:50]:
            cat   = n.get("category", "Personal")
            color = _CAT_COLOR.get(cat, "#6B7280")
            _tl_icon = CAT_ICON.get(cat, "fa-pen")
            date_label = d.strftime("%d %b %Y, %I:%M %p") if d else n.get("date", "")
            content = n.get("content", "")
            st.markdown(
                f'<div style="display:flex;gap:12px;margin:8px 0;padding:10px 14px;'
                f'background:#F8F9FA;border:1px solid #E5E7EB;border-radius:8px;'
                f'border-left:3px solid {color};">'
                f'<div style="min-width:140px;font-size:0.78rem;color:#9CA3AF;">{date_label}</div>'
                f'<div style="flex:1;">'
                f'<span style="background:{color}20;color:{color};'
                f'border-radius:12px;padding:1px 8px;font-size:0.72rem;font-weight:600;">'
                f'<i class="fas {_tl_icon}"></i> {cat}</span>'
                f'<div style="margin-top:4px;font-size:0.88rem;color:#1E1E2E;">'
                f'{content[:160]}{"…" if len(content)>160 else ""}</div>'
                f'</div></div>',
                unsafe_allow_html=True
            )
        if len(tl_notes) > 50:
            st.caption(f"Showing 50 of {len(tl_notes)} notes. Use Browse Notes tab to see all.")

    st.divider()

    # ── WEEKLY AI SUMMARY ─────────────────────────────────────────────
    st.markdown("**Weekly AI Summary**")
    if week_notes:
        if st.button("Generate Weekly Summary", type="primary", key="gen_weekly_summary"):
            with st.spinner("Analysing your week…"):
                week_text = "\n".join(
                    f"[{n.get('category','')}] {n.get('content','')[:100]}"
                    for n in week_notes[:25]
                )
                prompt = f"""You are Mufakkir, a personal brain assistant.
The user saved these notes this week:

{week_text}

Write a 2-3 sentence summary of their thinking this week:
- What topics dominated their mind?
- Any patterns or themes?
- One insight or observation.

Be personal, warm, and specific. Mention actual topics from the notes."""
                summary = generate(prompt)
                st.session_state["weekly_summary"] = summary

        if "weekly_summary" in st.session_state:
            st.markdown(
                f'<div style="background:#F0F0FF;border:1px solid #C7D2FE;border-radius:10px;'
                f'padding:16px 18px;font-size:0.95rem;color:#1E1E2E;line-height:1.6;">'
                f'{st.session_state["weekly_summary"]}</div>',
                unsafe_allow_html=True
            )
    else:
        st.caption("No notes this week yet. Start capturing thoughts!")

    st.divider()
    _show_mood_trends(all_notes)

    st.divider()
    _show_blind_spot(all_notes)

    st.divider()
    st.markdown("**☁️ Topic Clouds**")
    st.caption("Your notes grouped by category — hover over dots to read them.")
    from modules.brain.brain_map import render_topic_clouds
    render_topic_clouds(all_notes)
