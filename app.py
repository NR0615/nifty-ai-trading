
import streamlit as st
import pandas as pd

st.set_page_config(
    page_title="NIFTY AI Trading",
    page_icon="📈",
    layout="wide"
)

st.title("📈 NIFTY AI Trading Assistant")
st.caption("NIFTY 50 | 10-minute candle analysis")

st.info("Dashboard is running. Upstox connection is not configured yet.")

col1, col2, col3 = st.columns(3)

col1.metric("Market", "NIFTY 50")
col2.metric("AI Signal", "WAIT")
col3.metric("Timeframe", "10 Minutes")

st.subheader("AI Trading Strategy")

st.write("""
- Automatic support and resistance
- Strong bullish and bearish reversal candles
- EMA 20 / EMA 50 trend filter
- Sideways market detection
- Entry, stop-loss and 1:2 target
- CALL / PUT / WAIT signals
""")

st.warning("Live market data is not connected yet. No trading signal is being generated.")

st.subheader("Market Analysis")
st.write("Waiting for Upstox market data connection.")
