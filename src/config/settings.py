"""
RSI + L3 Orderbook Bot - IMPROVED Configuration v3.0
Target: 60%+ Win Rate

Zmiany względem v2.0:
1. Zaostrzenie progów RSI (30/70 zamiast 40/60)
2. Dodanie filtra trendu (EMA)
3. Wyższy minimalny L3 score
4. Bardziej realistyczne SL/TP
5. Wyłączenie BUY sygnałów (0% WR)
6. Multi-timeframe confirmation
"""
import os
from typing import List
from pydantic_settings import BaseSettings

class ImprovedSettings(BaseSettings):
    # Supabase Database
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    
    # Trading Parameters
    TRADING_PAIRS: List[str] = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    TIMEFRAME: str = "1m"
    ACCOUNT_BALANCE: float = 10000.0
    RISK_PER_TRADE: float = 0.01  # 1%
    
    # =========================================================================
    # POPRAWKA #1: Zaostrzenie progów RSI
    # Było: 40/60 → Teraz: 30/70 (klasyczne progi)
    # =========================================================================
    RSI_PERIOD: int = 14
    RSI_OVERSOLD: float = 30.0  # Było 40 - zbyt liberalne
    RSI_OVERBOUGHT: float = 70.0  # Było 60 - zbyt liberalne
    RSI_EXTREME_OVERSOLD: float = 20.0  # Było 25
    RSI_EXTREME_OVERBOUGHT: float = 80.0  # Było 75
    RSI_DYNAMIC_LOOKBACK: int = 50  # Było 20 - więcej kontekstu
    RSI_DYNAMIC_ADJUSTMENT: float = 3.0  # Było 5.0
    RSI_DIVERGENCE_LOOKBACK: int = 10  # Było 8
    RSI_FAILURE_SWING_REQUIRED: bool = True  # WŁĄCZONE! Było False
    
    # =========================================================================
    # POPRAWKA #2: Filtr Trendu (NOWE)
    # =========================================================================
    TREND_FILTER_ENABLED: bool = True
    EMA_FAST_PERIOD: int = 9
    EMA_SLOW_PERIOD: int = 21
    EMA_TREND_PERIOD: int = 50  # Główny filtr trendu
    
    # Zasada: 
    # - LONG tylko gdy cena > EMA50 (uptrend)
    # - SHORT tylko gdy cena < EMA50 (downtrend)
    REQUIRE_TREND_ALIGNMENT: bool = True
    
    # =========================================================================
    # POPRAWKA #3: Multi-Timeframe (NOWE)
    # =========================================================================
    MTF_ENABLED: bool = True
    MTF_HIGHER_TIMEFRAME: str = "5m"  # Potwierdzenie z 5m
    MTF_RSI_AGREEMENT_REQUIRED: bool = True  # RSI musi być zgodne na obu TF
    
    # =========================================================================
    # POPRAWKA #4: Sygnały LONG/SHORT
    # =========================================================================
    ALLOW_LONG_SIGNALS: bool = True   # WŁĄCZONE - z dodatkowymi filtrami
    ALLOW_SHORT_SIGNALS: bool = True  # WŁĄCZONE
    
    # =========================================================================
    # POPRAWKA #5: Zaostrzenie L3 Scoring
    # =========================================================================
    ORDERBOOK_DEPTH: int = 50
    ORDERBOOK_RANGE_PCT: float = 0.01  # ±1% (było 1.5%)
    ORDERBOOK_RANGE_PCT_WIDE: float = 0.02  # ±2% (było 2.5%)
    
    IMBALANCE_THRESHOLD: float = 0.25  # Było 0.15 - zaostrzenie
    IMBALANCE_STRONG_THRESHOLD: float = 0.40  # Było 0.30 - zaostrzenie
    
    DELTA_THRESHOLD_BTC: float = 500.0  # Było 300
    DELTA_THRESHOLD_ETH: float = 350.0  # Było 200
    DELTA_THRESHOLD_DEFAULT: float = 150.0  # Było 100
    
    STACKED_MULTIPLIER: float = 7.0  # Było 5.0
    ICEBERG_REFILL_COUNT: int = 4  # Było 3
    SPOOFING_TIMEOUT: int = 8  # Było 10
    
    # Scoring - wyższe wymagania
    SCORE_IMBALANCE_STRONG: int = 4  # Było 3
    SCORE_CUMULATIVE_DELTA: int = 3  # Było 2
    SCORE_ABSORPTION: int = 3  # Było 2
    SCORE_STACKED_ICEBERG: int = 2  # Było 1
    SCORE_NO_SPOOFING: int = 1
    SCORE_WIDE_IMBALANCE: int = 2  # Było 1
    SCORE_IMBALANCE_MOMENTUM: int = 2  # Było 1
    SCORE_TREND_ALIGNMENT: int = 3  # NOWE - bonus za zgodność z trendem
    SCORE_MTF_CONFIRMATION: int = 2  # NOWE - bonus za potwierdzenie MTF
    
    MIN_L3_SCORE_FOR_SIGNAL: int = 8  # Było 3 - ZAOSTRZENIE!
    
    # =========================================================================
    # POPRAWKA #6: SL/TP na bazie ATR
    # =========================================================================
    SL_MULTIPLIER_BASE: float = 1.5   # 1.5x ATR stop loss
    TP_MULTIPLIER_BASE: float = 3.0   # 3.0x ATR take profit (RR 1:2)
    
    # Fixed % SL/TP - WYŁĄCZONE, używamy ATR
    USE_FIXED_SL_TP: bool = False
    FIXED_SL_PCT: float = 0.3
    FIXED_TP_PCT: float = 0.6
    
    MAX_HOLD_TIME_MINUTES: int = 20
    
    # =========================================================================
    # POPRAWKA #7: Dodatkowe Filtry (NOWE)
    # =========================================================================
    
    # Volatility filter - nie handluj przy zbyt niskiej/wysokiej zmienności
    MIN_ATR_THRESHOLD: float = 0.0      # Wyłączony (było 0.001)
    MAX_ATR_THRESHOLD: float = 100.0    # Wyłączony (było 0.03)
    
    # Time filter - unikaj choppy hours
    AVOID_HOURS: List[int] = []  # Puste = handluj cały czas
    
    # Consecutive losses protection
    MAX_CONSECUTIVE_LOSSES: int = 3
    PAUSE_AFTER_LOSSES_MINUTES: int = 30
    
    # Minimum time between signals (anti-spam)
    MIN_SIGNAL_INTERVAL_SECONDS: int = 300  # 5 minut między sygnałami
    
    # =========================================================================
    # POPRAWKA #8: Lepszy Volume Filter
    # =========================================================================
    VOLUME_MA_PERIOD: int = 20
    VOLUME_RATIO_MIN: float = 1.2  # Było 1.0 - wymaga wyższego volume
    VOLUME_RATIO_HIGH: float = 2.0  # Bonus za wysoki volume
    
    # =========================================================================
    # POPRAWKA #9: Momentum Confirmation (NOWE)
    # =========================================================================
    MOMENTUM_ENABLED: bool = True
    MACD_FAST: int = 12
    MACD_SLOW: int = 26
    MACD_SIGNAL: int = 9
    REQUIRE_MACD_ALIGNMENT: bool = True  # MACD musi potwierdzać kierunek
    
    # =========================================================================
    # Logging & Other
    # =========================================================================
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "rsi_l3_bot_v3.log"
    
    class Config:
        env_file = ".env"
        extra = "ignore"  # Ignoruj nieznane zmienne


# Quick comparison
def print_changes():
    """Wyświetl kluczowe zmiany"""
    print("=" * 60)
    print("RSI L3 Bot v3.0 - KEY CHANGES FOR 60%+ WIN RATE")
    print("=" * 60)
    
    changes = [
        ("RSI Oversold", "40 → 30", "Zaostrzenie"),
        ("RSI Overbought", "60 → 70", "Zaostrzenie"),
        ("RSI Failure Swing", "OFF → ON", "Wymagane"),
        ("Trend Filter", "OFF → ON", "EMA50"),
        ("Multi-Timeframe", "OFF → ON", "5m confirmation"),
        ("LONG signals", "ON", "Z filtrami"),
        ("L3 Score Min", "3 → 8", "Zaostrzenie"),
        ("SL Multiplier", "1.3 → 1.5", "ATR-based"),
        ("TP Multiplier", "4.0 → 3.0", "ATR-based RR 1:2"),
        ("Volume Min", "1.0 → 1.2", "Wyższy wymóg"),
        ("Imbalance Threshold", "0.15 → 0.25", "Zaostrzenie"),
    ]
    
    for name, change, note in changes:
        print(f"  • {name}: {change} ({note})")
    
    print("=" * 60)


# Create settings instance
settings = ImprovedSettings()


if __name__ == "__main__":
    print_changes()
