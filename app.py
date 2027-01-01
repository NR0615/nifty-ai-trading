
import streamlit as st
import pandas as pd
import requests
import plotly.graph_objects as go
from datetime import datetime, date, timedelta, time
from zoneinfo import ZoneInfo
from urllib.parse import quote

# =========================================================
# CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="NIFTY AI Trading",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed"
)

IST = ZoneInfo("Asia/Kolkata")
API = "https://api.upstox.com"
INSTRUMENT = "NSE_INDEX|Nifty 50"
INTERVAL = 10
RR = 2.0

# =========================================================
# COLOURFUL DARK / LIGHT THEMES
# =========================================================

if "theme" not in st.session_state:
    st.session_state.theme = "Dark"

theme_choice = st.sidebar.radio(
    "🎨 Choose Dashboard Theme",
    ["Dark", "Light"],
    index=0 if st.session_state.theme == "Dark" else 1,
    horizontal=True
)
st.session_state.theme = theme_choice

if theme_choice == "Dark":
    bg = "#0B1220"
    panel = "#172338"
    text = "#F1F5F9"
    muted = "#A7B4C8"
    border = "#293B56"
else:
    bg = "#F1F5F9"
    panel = "#FFFFFF"
    text = "#172033"
    muted = "#64748B"
    border = "#D8E1ED"

st.markdown(f"""
<style>
.stApp {{
    background: {bg};
    color: {text};
}}
[data-testid="stHeader"] {{
    background: transparent;
}}
[data-testid="stSidebar"] {{
    background: {panel};
}}
h1, h2, h3, p, label {{
    color: {text};
}}
.metric-card {{
    background: {panel};
    border: 1px solid {border};
    border-radius: 15px;
    padding: 17px;
    margin: 5px 0;
}}
.metric-label {{
    color: {muted};
    font-size: 13px;
}}
.metric-value {{
    color: {text};
    font-size: 25px;
    font-weight: 800;
}}
.call-card {{
    background: linear-gradient(135deg,#064E3B,#059669);
    padding: 23px;
    border-radius: 17px;
    color: white;
    text-align: center;
}}
.put-card {{
    background: linear-gradient(135deg,#7F1D1D,#DC2626);
    padding: 23px;
    border-radius: 17px;
    color: white;
    text-align: center;
}}
.wait-card {{
    background: linear-gradient(135deg,#78350F,#D97706);
    padding: 23px;
    border-radius: 17px;
    color: white;
    text-align: center;
}}
.small-note {{
    color: {muted};
    font-size: 12px;
}}
div.stButton > button {{
    border-radius: 10px;
    font-weight: 700;
}}
</style>
""", unsafe_allow_html=True)

# =========================================================
# HEADER
# =========================================================

st.title("📈 NIFTY AI TRADING")
st.caption("NIFTY 50 | 10-Minute Bullish/Bearish Trend Structure & Retest System")

now = datetime.now(IST)

st.markdown(
    f"**Date:** {now.strftime('%d %B %Y')}  |  "
    f"**Time:** {now.strftime('%I:%M:%S %p')} IST"
)

# =========================================================
# UPSTOX AUTHENTICATION
# =========================================================

def get_token():
    try:
        return st.secrets["UPSTOX_ACCESS_TOKEN"]
    except Exception:
        return ""

def get_headers():
    token = get_token()
    if not token:
        raise ValueError(
            "Upstox access token is missing. Add it in Streamlit Secrets."
        )
    return {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

# =========================================================
# CANDLE DATA FUNCTIONS
# =========================================================

def normalize_candles(raw):
    if not raw:
        return pd.DataFrame()

    df = pd.DataFrame(
        raw,
        columns=[
            "timestamp", "open", "high", "low",
            "close", "volume", "oi"
        ]
    )

    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["timestamp"] = df["timestamp"].dt.tz_convert(IST)

    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["timestamp", "open", "high", "low", "close"])
    df = df.sort_values("timestamp").drop_duplicates("timestamp")
    df = df.reset_index(drop=True)

    return df

@st.cache_data(ttl=20, show_spinner=False)
def get_live_candles(token, refresh_key):
    url = (
        f"{API}/v3/historical-candle/intraday/"
        f"{quote(INSTRUMENT, safe='')}/minutes/10"
    )

    response = requests.get(
        url,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        },
        timeout=20
    )
    response.raise_for_status()

    raw = response.json().get("data", {}).get("candles", [])
    return normalize_candles(raw)

def get_historical_chunk(token, start_date, end_date):
    url = (
        f"{API}/v3/historical-candle/"
        f"{quote(INSTRUMENT, safe='')}/minutes/10/"
        f"{end_date.isoformat()}/{start_date.isoformat()}"
    )

    response = requests.get(
        url,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        },
        timeout=30
    )
    response.raise_for_status()

    raw = response.json().get("data", {}).get("candles", [])
    return normalize_candles(raw)

def get_historical_data(token, start_date, end_date):
    frames = []
    current = start_date

    while current <= end_date:
        chunk_end = min(current + timedelta(days=27), end_date)

        chunk = get_historical_chunk(token, current, chunk_end)

        if not chunk.empty:
            frames.append(chunk)

        current = chunk_end + timedelta(days=1)

    if not frames:
        return pd.DataFrame()

    return (
        pd.concat(frames)
        .drop_duplicates("timestamp")
        .sort_values("timestamp")
        .reset_index(drop=True)
    )

# =========================================================
# COMPLETED CANDLES ONLY
# =========================================================

def completed_candles(df):
    if df.empty:
        return df

    current_time = pd.Timestamp.now(tz=IST)
    candle_end = df["timestamp"] + pd.Timedelta(minutes=10)

    return df.loc[candle_end <= current_time].copy().reset_index(drop=True)

# =========================================================
# STRATEGY ENGINE
# =========================================================



def current_levels(day_df):
    """Return the currently valid support/resistance for the live dashboard."""
    if day_df.empty:
        return None, None

    df = day_df.sort_values("timestamp").reset_index(drop=True)
    opening = df[
        (df["timestamp"].dt.hour == 9) &
        (df["timestamp"].dt.minute == 15)
    ]
    if opening.empty:
        return None, None

    first = opening.iloc[0]
    support = float(first["low"])
    resistance = float(first["high"])
    cutoff = first["timestamp"].replace(hour=10, minute=45)

    for i in range(2, len(df)):
        candle_time = df.iloc[i]["timestamp"]
        if candle_time < cutoff:
            continue

        left, middle, right = df.iloc[i - 2], df.iloc[i - 1], df.iloc[i]
        if float(middle["high"]) > float(left["high"]) and float(middle["high"]) >= float(right["high"]):
            resistance = float(middle["high"])
        if float(middle["low"]) < float(left["low"]) and float(middle["low"]) <= float(right["low"]):
            support = float(middle["low"])

    return support, resistance


def find_setups(day_df):
    """
    Two-sided trend-structure strategy:
    - Opening wick levels are fixed until 10:45 AM.
    - After 10:45 AM, confirmed 3-candle swing highs/lows are tracked.
    - Bullish structure: higher high + higher low, then resistance breakout,
      support retest, bullish confirmation. Generate CALL.
    - Bearish structure: lower high + lower low, then support breakdown,
      resistance retest, bearish confirmation. Generate PUT.
    - Entry at confirmation close; SL at retest candle extreme; target 1:2.
    """
    if day_df.empty:
        return []

    df = day_df.sort_values("timestamp").reset_index(drop=True)
    opening = df[
        (df["timestamp"].dt.hour == 9) &
        (df["timestamp"].dt.minute == 15)
    ]
    if opening.empty:
        return []

    first_index = opening.index[0]
    first = df.iloc[first_index]
    support = float(first["low"])
    resistance = float(first["high"])
    cutoff = first["timestamp"].replace(hour=10, minute=45)

    swing_highs = []
    swing_lows = []
    breakout_level = None
    breakout_index = None
    breakdown_level = None
    breakdown_index = None
    pending_retest = None
    signals = []

    for i in range(first_index + 1, len(df)):
        candle = df.iloc[i]
        h, l = float(candle["high"]), float(candle["low"])
        c, o = float(candle["close"]), float(candle["open"])
        bullish, bearish = c > o, c < o

        # Opening wick levels remain fixed through 10:45 AM.
        # Thereafter update levels only from confirmed 3-candle swings.
        if candle["timestamp"] >= cutoff and i >= first_index + 2:
            left, middle, right = df.iloc[i - 2], df.iloc[i - 1], df.iloc[i]
            mh = float(middle["high"])
            ml = float(middle["low"])

            if mh > float(left["high"]) and mh >= float(right["high"]):
                swing_highs.append((i - 1, mh))
                resistance = mh

            if ml < float(left["low"]) and ml <= float(right["low"]):
                swing_lows.append((i - 1, ml))
                support = ml

        # Confirmation candle must break the retest candle extreme.
        if pending_retest is not None:
            direction = pending_retest["direction"]
            confirmed = (
                direction == "CALL" and bullish and c > pending_retest["high"]
            ) or (
                direction == "PUT" and bearish and c < pending_retest["low"]
            )

            if confirmed:
                entry = c
                sl = pending_retest["low"] if direction == "CALL" else pending_retest["high"]
                risk = entry - sl if direction == "CALL" else sl - entry
                if risk > 0:
                    signals.append({
                        "signal": direction,
                        "setup": (
                            "Bullish structure - resistance breakout and support retest"
                            if direction == "CALL"
                            else "Bearish structure - support breakdown and resistance retest"
                        ),
                        "entry": entry,
                        "stop": sl,
                        "target": entry + RR * risk if direction == "CALL" else entry - RR * risk,
                        "setup_time": pending_retest["time"],
                        "confirmation_time": candle["timestamp"],
                        "support": support,
                        "resistance": resistance
                    })
            pending_retest = None
            continue

        if candle["timestamp"] < cutoff:
            continue

        bullish_structure = (
            len(swing_highs) >= 2 and
            len(swing_lows) >= 2 and
            swing_highs[-1][1] > swing_highs[-2][1] and
            swing_lows[-1][1] > swing_lows[-2][1]
        )
        bearish_structure = (
            len(swing_highs) >= 2 and
            len(swing_lows) >= 2 and
            swing_highs[-1][1] < swing_highs[-2][1] and
            swing_lows[-1][1] < swing_lows[-2][1]
        )

        # Start a bullish breakout only when both swing sequences rise.
        active_resistance = swing_highs[-1][1] if swing_highs else resistance
        if (
            bullish_structure and breakout_index is None
            and breakdown_index is None and c > active_resistance
        ):
            breakout_level = active_resistance
            support = breakout_level
            breakout_index = i
            continue

        # Start a bearish breakdown only when both swing sequences fall.
        active_support = swing_lows[-1][1] if swing_lows else support
        if (
            bearish_structure and breakdown_index is None
            and breakout_index is None and c < active_support
        ):
            breakdown_level = active_support
            resistance = breakdown_level
            breakdown_index = i
            continue

        # Broken resistance becomes support: wait for retest and hold.
        if breakout_index is not None and i > breakout_index:
            if l <= breakout_level and c > breakout_level:
                pending_retest = {
                    "direction": "CALL",
                    "high": h,
                    "low": l,
                    "time": candle["timestamp"]
                }
                breakout_index, breakout_level = None, None
                continue

            if c < breakout_level:
                resistance = breakout_level
                breakout_index, breakout_level = None, None

        # Broken support becomes resistance: wait for retest and rejection.
        if breakdown_index is not None and i > breakdown_index:
            if h >= breakdown_level and c < breakdown_level:
                pending_retest = {
                    "direction": "PUT",
                    "high": h,
                    "low": l,
                    "time": candle["timestamp"]
                }
                breakdown_index, breakdown_level = None, None
                continue

            if c > breakdown_level:
                support = breakdown_level
                breakdown_index, breakdown_level = None, None

    return signals


# =========================================================
# DAILY BACKTEST ENGINE
# =========================================================

def simulate_trade(day_df, setup):
    entry_time = pd.Timestamp(setup["confirmation_time"])
    entry = float(setup["entry"])
    stop = float(setup["stop"])
    target = float(setup["target"])
    direction = setup["signal"]

    after_entry = day_df[
        day_df["timestamp"] > entry_time
    ].copy()

    result = "EOD"
    exit_price = None
    exit_time = None

    for _, candle in after_entry.iterrows():
        high = float(candle["high"])
        low = float(candle["low"])

        if direction == "CALL":
            stop_hit = low <= stop
            target_hit = high >= target
        else:
            stop_hit = high >= stop
            target_hit = low <= target

        # Conservative assumption if both hit in same candle.
        if stop_hit:
            result = "LOSS"
            exit_price = stop
            exit_time = candle["timestamp"]
            break

        if target_hit:
            result = "WIN"
            exit_price = target
            exit_time = candle["timestamp"]
            break

    if exit_price is None:
        last = day_df.iloc[-1]
        exit_price = float(last["close"])
        exit_time = last["timestamp"]

        if direction == "CALL":
            pnl = exit_price - entry
        else:
            pnl = entry - exit_price

        result = "WIN" if pnl > 0 else "LOSS" if pnl < 0 else "BREAKEVEN"

    if result == "WIN":
        pnl = abs(target - entry)
    elif result == "LOSS":
        pnl = -abs(entry - stop)

    return {
        "Date": entry_time.strftime("%Y-%m-%d"),
        "Signal": direction,
        "Setup": setup["setup"],
        "Entry Time": entry_time.strftime("%H:%M"),
        "Exit Time": exit_time.strftime("%H:%M"),
        "Entry": round(entry, 2),
        "Stop Loss": round(stop, 2),
        "Target": round(target, 2),
        "Exit Price": round(exit_price, 2),
        "Result": result,
        "P&L Points": round(pnl, 2),
        "_exit_timestamp": exit_time
    }

def run_backtest(df):
    if df.empty:
        return pd.DataFrame()

    df = df.copy()
    df["date"] = df["timestamp"].dt.date

    trades = []

    for _, day_df in df.groupby("date", sort=True):
        day_df = day_df.sort_values("timestamp").reset_index(drop=True)

        setups = find_setups(day_df)
        last_exit_time = None

        for setup in setups:
            entry_time = pd.Timestamp(setup["confirmation_time"])

            # Do not open a new trade while the previous trade is active.
            if last_exit_time is not None and entry_time <= last_exit_time:
                continue

            trade = simulate_trade(day_df, setup)

            if trade:
                trade["_exit_timestamp"] = pd.Timestamp(
                    trade.pop("_exit_timestamp")
                )
                last_exit_time = trade["_exit_timestamp"]
                trades.append(trade)

    results = pd.DataFrame(trades)

    if not results.empty:
        results = results.drop(columns=["_exit_timestamp"], errors="ignore")

    return results

# =========================================================
# CHART
# =========================================================

def create_chart(df, support=None, resistance=None, setup=None):
    fig = go.Figure()

    fig.add_trace(go.Candlestick(
        x=df["timestamp"],
        open=df["open"],
        high=df["high"],
        low=df["low"],
        close=df["close"],
        name="NIFTY 50",
        increasing_line_color="#10B981",
        decreasing_line_color="#EF4444"
    ))

    if support is not None:
        fig.add_hline(
            y=support,
            line_color="#3B82F6",
            line_dash="dash",
            annotation_text="SUPPORT",
            annotation_position="bottom left"
        )

    if resistance is not None:
        fig.add_hline(
            y=resistance,
            line_color="#F59E0B",
            line_dash="dash",
            annotation_text="RESISTANCE",
            annotation_position="top left"
        )

    if setup:
        fig.add_hline(
            y=setup["entry"],
            line_color="#10B981",
            line_dash="dot",
            annotation_text="ENTRY"
        )
        fig.add_hline(
            y=setup["stop"],
            line_color="#EF4444",
            line_dash="dot",
            annotation_text="STOP LOSS"
        )
        fig.add_hline(
            y=setup["target"],
            line_color="#A855F7",
            line_dash="dot",
            annotation_text="TARGET"
        )

    fig.update_layout(
        template="plotly_dark" if theme_choice == "Dark" else "plotly_white",
        height=470,
        margin=dict(l=5, r=5, t=25, b=5),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h"),
        paper_bgcolor=bg,
        plot_bgcolor=panel,
        font=dict(color=text)
    )

    return fig

# =========================================================
# TABS
# =========================================================

tab_live, tab_backtest, tab_rules = st.tabs([
    "📊 LIVE SIGNAL",
    "📈 BACKTEST",
    "📘 STRATEGY RULES"
])

# =========================================================
# LIVE SIGNAL TAB
# =========================================================

with tab_live:

    col1, col2 = st.columns([3, 1])

    with col1:
        st.subheader("NIFTY 50 Live Analysis")

    with col2:
        if st.button("🔄 Refresh Data", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    token = get_token()

    if not token:
        st.error(
            "Upstox token missing. Add UPSTOX_ACCESS_TOKEN "
            "in Streamlit Community Cloud → Settings → Secrets."
        )
    else:
        try:
            with st.spinner("Loading NIFTY 50 candles..."):
                live_df = get_live_candles(token, int(now.timestamp()))

            live_df = completed_candles(live_df)

            today_df = live_df[
                live_df["timestamp"].dt.date == now.date()
            ].copy().reset_index(drop=True)

            if today_df.empty:
                st.warning("No completed NIFTY candles available today.")
            else:
                signals = find_setups(today_df)
                setup = signals[-1] if signals else None

                support, resistance = current_levels(today_df)

                if setup:
                    signal = setup["signal"]

                    if signal == "CALL":
                        st.markdown(
                            '<div class="call-card">'
                            '<h1>🟢 CALL SIGNAL</h1>'
                            '<h3>BULLISH CONFIRMATION</h3>'
                            '</div>',
                            unsafe_allow_html=True
                        )
                    else:
                        st.markdown(
                            '<div class="put-card">'
                            '<h1>🔴 PUT SIGNAL</h1>'
                            '<h3>BEARISH CONFIRMATION</h3>'
                            '</div>',
                            unsafe_allow_html=True
                        )

                    st.markdown(f"**Setup:** {setup['setup']}")

                    a, b, c = st.columns(3)

                    a.metric("ENTRY", f"{setup['entry']:.2f}")
                    b.metric("STOP LOSS", f"{setup['stop']:.2f}")
                    c.metric("TARGET", f"{setup['target']:.2f}")

                    st.success("Confirmation candle completed.")
                else:
                    st.markdown(
                        '<div class="wait-card">'
                        '<h1>🟡 WAIT</h1>'
                        '<h3>WAITING FOR VALID CONFIRMATION</h3>'
                        '</div>',
                        unsafe_allow_html=True
                    )

                    st.info(
                        "No confirmed CALL or PUT setup yet. "
                        "Wait for the next completed 10-minute candle."
                    )

                st.markdown("### 📍 Support & Resistance")

                a, b = st.columns(2)

                if support is not None:
                    a.metric("Opening Candle Support", f"{support:.2f}")
                    b.metric("Opening Candle Resistance", f"{resistance:.2f}")

                st.markdown("### 🕯️ NIFTY 50 Candlestick Chart")

                st.plotly_chart(
                    create_chart(today_df, support, resistance, setup),
                    use_container_width=True
                )

                st.caption(
                    "Only completed 10-minute candles are used. "
                    "Refresh manually to update the analysis."
                )

                st.markdown("### 📋 Today's Confirmed Signals")

                if signals:
                    signal_table = pd.DataFrame([
                        {
                            "Signal": s["signal"],
                            "Setup": s["setup"],
                            "Entry Time": s["confirmation_time"].strftime("%H:%M"),
                            "Entry": round(s["entry"], 2),
                            "Stop Loss": round(s["stop"], 2),
                            "Target": round(s["target"], 2)
                        }
                        for s in signals
                    ])

                    st.dataframe(
                        signal_table,
                        use_container_width=True,
                        hide_index=True
                    )

                    st.metric("Total Signals Today", len(signals))
                else:
                    st.info("No confirmed signals yet.")

        except Exception as e:
            st.error(f"Live data error: {e}")

# =========================================================
# BACKTEST TAB
# =========================================================

with tab_backtest:

    st.subheader("📈 Historical Strategy Backtesting")

    st.info(
        "Backtest uses NIFTY 50 spot points, not option premiums. "
        "It excludes brokerage, taxes, slippage and option pricing."
    )

    c1, c2 = st.columns(2)

    with c1:
        start_date = st.date_input(
            "Start Date",
            value=date.today() - timedelta(days=30),
            max_value=date.today()
        )

    with c2:
        end_date = st.date_input(
            "End Date",
            value=date.today(),
            max_value=date.today()
        )

    if start_date > end_date:
        st.error("Start date cannot be after end date.")

    elif st.button("🚀 RUN BACKTEST", type="primary", use_container_width=True):

        if not token:
            st.error("Please add your Upstox access token first.")
        else:
            try:
                with st.spinner("Downloading historical NIFTY candles..."):
                    history = get_historical_data(
                        token, start_date, end_date
                    )

                if history.empty:
                    st.warning("No historical candles found.")
                else:
                    with st.spinner("Running strategy backtest..."):
                        results = run_backtest(history)

                    st.session_state.backtest_results = results

                    if results.empty:
                        st.warning("No valid confirmed trades found.")
                    else:
                        st.success("Backtest completed successfully!")

            except Exception as e:
                st.error(f"Backtest error: {e}")

    results = st.session_state.get(
        "backtest_results", pd.DataFrame()
    )

    if not results.empty:

        total = len(results)
        wins = int((results["Result"] == "WIN").sum())
        losses = int((results["Result"] == "LOSS").sum())
        breakeven = int((results["Result"] == "BREAKEVEN").sum())

        calls = int((results["Signal"] == "CALL").sum())
        puts = int((results["Signal"] == "PUT").sum())

        win_rate = wins / total * 100
        net_points = results["P&L Points"].sum()

        st.markdown("### 📊 Performance Dashboard")

        m1, m2, m3 = st.columns(3)
        m1.metric("Total Trades", total)
        m2.metric("Win Rate", f"{win_rate:.2f}%")
        m3.metric("Net Points", f"{net_points:.2f}")

        m4, m5, m6 = st.columns(3)
        m4.metric("Winning Trades", wins)
        m5.metric("Losing Trades", losses)
        m6.metric("Breakeven", breakeven)

        m7, m8 = st.columns(2)
        m7.metric("CALL Trades", calls)
        m8.metric("PUT Trades", puts)

        st.markdown("### 🥧 Trade Results")

        chart = go.Figure(data=[go.Pie(
            labels=["Wins", "Losses", "Breakeven"],
            values=[wins, losses, breakeven],
            hole=0.55,
            marker=dict(colors=["#10B981", "#EF4444", "#F59E0B"])
        )])

        chart.update_layout(
            template="plotly_dark" if theme_choice == "Dark" else "plotly_white",
            height=330,
            paper_bgcolor=bg,
            font=dict(color=text)
        )

        st.plotly_chart(chart, use_container_width=True)

        st.markdown("### 📋 Complete Trade History")

        st.dataframe(
            results,
            use_container_width=True,
            hide_index=True
        )

        csv = results.to_csv(index=False).encode("utf-8")

        st.download_button(
            "⬇️ Download Trade History CSV",
            data=csv,
            file_name="nifty_backtest_results.csv",
            mime="text/csv",
            use_container_width=True
        )

        st.caption(
            "If stop-loss and target are both touched in the same "
            "10-minute candle, the backtest assumes stop-loss first. "
            "Trades still open at the end of the day are closed at "
            "the final available candle close."
        )

# =========================================================
# STRATEGY RULES TAB
# =========================================================

with tab_rules:

    st.subheader("📘 Your Trading Strategy")

    st.markdown("""
    ### 1. First Candle Support and Resistance

    - First 10-minute candle: 09:15–09:25.
    - Full wick high = Resistance; full wick low = Support.
    - Opening levels remain fixed through 10:45 AM.
    - From 10:45 AM onward, confirmed swing highs/lows refresh resistance/support.

    ### 2. Bullish Trend Structure → CALL 🟢

    - After 10:45 AM, identify confirmed swing highs and swing lows.
    - Require the latest swing high to be higher than the previous swing high.
    - Require the latest swing low to be higher than the previous swing low.
    - Wait for a candle to close above the latest confirmed swing high.
    - Broken resistance becomes new support.
    - Wait for price to pull back to that support and close above it.
    - The next completed bullish candle must close above the retest candle high.

    ### 3. Bearish Trend Structure → PUT 🔴

    - Require the latest swing high to be lower than the previous swing high.
    - Require the latest swing low to be lower than the previous swing low.
    - Wait for a candle to close below the latest confirmed swing low.
    - Broken support becomes new resistance.
    - Wait for price to pull back to that resistance and close below it.
    - The next completed bearish candle must close below the retest candle low.

    ### 4. Risk Management

    - Risk / Reward = 1:2.
    - CALL stop-loss = retest candle low.
    - PUT stop-loss = retest candle high.
    - Entry = confirmation candle close.
    - Target = 2 times the risk distance.
    """)

    st.warning(
        "This application provides rule-based signals, not guaranteed "
        "predictions. Test thoroughly in paper trading before considering "
        "any live use."
    )

# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "NIFTY AI TRADING | Rule-based strategy | "
    "10-minute candles | CALL / PUT / WAIT"
)