"""
RSI + L3 Orderbook Bot - Configuration
"""
import os
from typing import List
from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    # Supabase Database
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "https://iqqmbzznwpheqiihnjhz.supabase.co")
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    
    # Binance API (opcjonalnie - dla wykonywania zleceń)
    BINANCE_API_KEY: str = os.getenv("BINANCE_API_KEY", "")
    BINANCE_API_SECRET: str = os.getenv("BINANCE_API_SECRET", "")
    
    # Tardis.dev (opcjonalnie - dla prawdziwego L3)
    TARDIS_API_KEY: str = os.getenv("TARDIS_API_KEY", "")
    
    # Trading Parameters
    TRADING_PAIRS: List[str] = ["BTCUSDT", "ETHUSDT"]  # Multi-pair support
    TRADING_PAIR: str = "BTCUSDT"  # Backward compatibility (deprecated)
    TIMEFRAME: str = "1m"  # 1 minute candles
    ACCOUNT_BALANCE: float = 10000.0  # USD
    RISK_PER_TRADE: float = 0.01  # 1% risk per trade
    
    # RSI Settings
    RSI_PERIOD: int = 14
    RSI_OVERSOLD: float = 40.0  # Obniżony dla testów (było 30)
    RSI_OVERBOUGHT: float = 60.0  # Obniżony dla testów (było 70)
    RSI_EXTREME_OVERSOLD: float = 25.0  # Ekstremalny oversold
    RSI_EXTREME_OVERBOUGHT: float = 75.0  # Ekstremalny overbought
    RSI_DYNAMIC_LOOKBACK: int = 20  # Ile świec wstecz sprawdzać dla dynamicznych progów
    RSI_DYNAMIC_ADJUSTMENT: float = 5.0  # Przesunięcie progu po ekstremalnym RSI
    RSI_DIVERGENCE_LOOKBACK: int = 8  # Ile świec wstecz dla divergence (5-8)
    RSI_FAILURE_SWING_REQUIRED: bool = False  # Wyłączone dla testów (było True)
    
    # ATR Settings
    ATR_PERIOD: int = 14
    
    # Volume Settings
    VOLUME_MA_PERIOD: int = 20
    VOLUME_RATIO_HIGH: float = 1.5  # Wysoki wolumen
    VOLUME_RATIO_LOW: float = 0.8   # Niski wolumen
    
    # L3 Orderbook Settings
    ORDERBOOK_DEPTH: int = 50  # Ile poziomów pobierać
    ORDERBOOK_RANGE_PCT: float = 0.015  # ±1.5% od mid price dla imbalance (było 0.003)
    ORDERBOOK_RANGE_PCT_WIDE: float = 0.025  # ±2.5% od mid price (szerszy zakres, było 0.006)
    
    # Ważony Scoring L3 (nowy system punktowy)
    IMBALANCE_THRESHOLD: float = 0.15  # Obniżony dla testów (było 0.2)
    IMBALANCE_STRONG_THRESHOLD: float = 0.30  # Obniżony dla testów (było 0.35)
    
    # Delta thresholds per pair (contracts)
    DELTA_THRESHOLD_BTC: float = 300.0  # BTC
    DELTA_THRESHOLD_ETH: float = 200.0  # ETH (mniejsza płynność)
    DELTA_THRESHOLD_DEFAULT: float = 100.0  # Inne pary
    
    STACKED_MULTIPLIER: float = 5.0  # Duże zlecenie = 5x średniej
    ICEBERG_REFILL_COUNT: int = 3  # 3+ refills w 30 sekund
    SPOOFING_TIMEOUT: int = 10  # Zlecenie znika w <10 sekund
    ORDER_PULLING_TIMEOUT: int = 30  # Sekundy na wykrycie order pulling
    
    # Scoring Points dla L3 patternów
    SCORE_IMBALANCE_STRONG: int = 3  # Imbalance > 0.4 → +3 punkty (najsilniejszy)
    SCORE_CUMULATIVE_DELTA: int = 2  # Delta > threshold → +2 punkty  
    SCORE_ABSORPTION: int = 2  # Bullish/Bearish absorption → +2 punkty
    SCORE_STACKED_ICEBERG: int = 1  # Stacked/Iceberg → +1 punkt
    SCORE_NO_SPOOFING: int = 1  # Brak spoofingu → +1 punkt
    SCORE_WIDE_IMBALANCE: int = 1  # Imbalance w szerokim zakresie ±0.6% → +1 punkt
    SCORE_IMBALANCE_MOMENTUM: int = 1  # Imbalance rośnie przez 3 updates → +1 punkt
    MIN_L3_SCORE_FOR_SIGNAL: int = 3  # Obniżony dla testów (było 5)
    
    # SL/TP Settings (Initial)
    SL_MULTIPLIER_BASE: float = 1.3  # ATR multiplier for stop loss
    TP_MULTIPLIER_BASE: float = 4.0  # ATR multiplier for take profit (RR 1:3)
    MAX_HOLD_TIME_MINUTES: int = 20  # Hard exit po 20 minutach
    
    # Adaptation Settings
    TARGET_HOLD_TIME_MIN: float = 10.0  # Minimalny czas trwania trade'u
    TARGET_HOLD_TIME_MAX: float = 15.0  # Maksymalny czas trwania trade'u
    TARGET_HOLD_TIME_AVG: float = 12.0  # Celowy średni czas
    ADAPTATION_MIN_TRADES: int = 10  # Minimum trade'ów do adaptacji
    ADAPTATION_HISTORY_SIZE: int = 20  # Ile ostatnich trade'ów brać pod uwagę
    
    # WebSocket Settings
    BINANCE_WS_FUTURES: str = "wss://fstream.binance.com/stream"
    BINANCE_WS_SPOT: str = "wss://stream.binance.com:9443/ws"
    BINANCE_REST_FUTURES: str = "https://fapi.binance.com/fapi/v1"
    BINANCE_REST_SPOT: str = "https://api.binance.com/api/v3"
    
    # Snapshot Settings
    ORDERBOOK_SNAPSHOT_INTERVAL: int = 10  # Zapisz snapshot co 10 sekund
    
    # Logging
    LOG_LEVEL: str = "INFO"  # Wróciliśmy do INFO
    LOG_FILE: str = "rsi_l3_bot.log"
    
    # Paper Trading (domyślnie włączone)
    PAPER_TRADING: bool = True  # False = live trading z real money
    
    class Config:
        env_file = ".env"
        extra = "ignore"

@lru_cache()
def get_settings() -> Settings:
    """
    Cached settings instance
    """
    return Settings()

def get_delta_threshold(pair: str) -> float:
    """
    Get delta threshold for specific trading pair
    """
    if 'BTC' in pair.upper():
        return settings.DELTA_THRESHOLD_BTC
    elif 'ETH' in pair.upper():
        return settings.DELTA_THRESHOLD_ETH
    else:
        return settings.DELTA_THRESHOLD_DEFAULT

# Singleton instance
settings = get_settings()
