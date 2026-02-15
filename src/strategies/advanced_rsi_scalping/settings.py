"""
Advanced RSI Scalping Strategy - Settings v1.0
Zaawansowana strategia scalpingowa RSI (3-15 min) z pełnym potwierdzeniem wszystkich warunków

Kluczowe zasady:
- Sygnał TYLKO gdy WSZYSTKIE warunki są spełnione jednocześnie
- EMA i MACD jako obowiązkowe filtry trendu i momentum  
- Filtr minimalnego wolumenu (tick volume)
- Trend following TYLKO na USD/JPY i USD/PLN
- Mean-reversion na pozostałych parach
"""
import os
from typing import List, Set
from dataclasses import dataclass, field
from enum import Enum


class TradingMode(Enum):
    """Tryb handlu dla danej pary"""
    TREND_FOLLOWING = "trend_following"
    MEAN_REVERSION = "mean_reversion"


@dataclass
class ScalpingSettings:
    """
    Konfiguracja zaawansowanej strategii RSI Scalping
    Wszystkie parametry zgodne z dokumentacją strategii
    """
    
    # =========================================================================
    # PODSTAWOWE USTAWIENIA RSI (styl Connorsa)
    # =========================================================================
    RSI_PERIOD: int = 2  # Okres 2-5, najlepiej 2-3 dla maksymalnej czułości
    RSI_OVERSOLD: float = 10.0  # Próg oversold (<10 lub <5)
    RSI_OVERBOUGHT: float = 90.0  # Próg overbought (>90 lub >95)
    RSI_OVERSOLD_AGGRESSIVE: float = 5.0  # Bardziej agresywny próg
    RSI_OVERBOUGHT_AGGRESSIVE: float = 95.0  # Bardziej agresywny próg
    RSI_MODERATE_OVERSOLD: float = 20.0  # Dla mniej agresywnych sygnałów
    RSI_MODERATE_OVERBOUGHT: float = 80.0  # Dla mniej agresywnych sygnałów
    
    # =========================================================================
    # TIMEFRAME I CZAS TRWANIA
    # =========================================================================
    TIMEFRAME: str = "1m"  # M1 lub M5
    ALTERNATIVE_TIMEFRAME: str = "5m"  # Dla potwierdzenia MTF
    HIGHER_TIMEFRAME: str = "15m"  # Dla EMA(50) wyższego interwału
    
    POSITION_DURATION_MIN: int = 3  # Minimum 3 minuty
    POSITION_DURATION_MAX: int = 15  # Maximum 15 minut
    
    # =========================================================================
    # EMA (Exponential Moving Average) - OBOWIĄZKOWY FILTR
    # =========================================================================
    EMA_FAST_PERIOD: int = 8  # EMA(8)
    EMA_SLOW_PERIOD: int = 21  # EMA(21)
    EMA_TREND_PERIOD: int = 50  # EMA(50) - wyższy interwał M15/H1
    
    # Zasada:
    # - Dla long: EMA(8) > EMA(21) (trend wzrostowy lub neutralny)
    # - Dla short: EMA(8) < EMA(21) (trend spadkowy lub neutralny)
    # - Dodatkowy filtr: EMA(50) na M15/H1 dla długoterminowego trendu
    EMA_FILTER_REQUIRED: bool = True
    EMA_HIGHER_TF_REQUIRED: bool = True  # Czy wymagać zgodności z EMA(50) na wyższym TF
    
    # =========================================================================
    # MACD - OBOWIĄZKOWY FILTR MOMENTUM
    # =========================================================================
    MACD_FAST: int = 12  # Standardowe (lub 8 dla szybszych)
    MACD_SLOW: int = 26  # Standardowe (lub 17 dla szybszych)
    MACD_SIGNAL: int = 9  # Linia sygnału
    
    # Alternatywne szybkie ustawienia dla scalpingu
    MACD_FAST_SCALPING: int = 8
    MACD_SLOW_SCALPING: int = 17
    MACD_SIGNAL_SCALPING: int = 9
    
    USE_FAST_MACD: bool = True  # Użyj szybszych ustawień MACD
    
    # Zasada:
    # - Dla long: MACD > Signal LUB histogram rośnie i > 0
    # - Dla short: MACD < Signal LUB histogram spada i < 0
    MACD_FILTER_REQUIRED: bool = True
    MACD_HISTOGRAM_CONFIRMATION: bool = True  # Dodatkowa walidacja histogramu
    
    # =========================================================================
    # MINIMALNY WOLUMEN (TICK VOLUME) - OBOWIĄZKOWY FILTR
    # =========================================================================
    VOLUME_FILTER_REQUIRED: bool = True
    VOLUME_MA_PERIOD: int = 20  # Średnia z ostatnich 20 świec
    VOLUME_RATIO_THRESHOLD: float = 1.5  # 150% średniej = minimum
    VOLUME_HIGH_THRESHOLD: float = 2.0  # 200% = wysoki wolumen (bonus)
    VOLUME_ABSOLUTE_MIN: int = 1000  # Stały próg (dostosuj do pary)
    
    # Unikaj handlu w "thin markets" (niska aktywność)
    AVOID_LOW_VOLUME_PERIODS: bool = True
    
    # =========================================================================
    # CANDLESTICK PATTERNS - OBOWIĄZKOWE
    # =========================================================================
    REQUIRE_REVERSAL_PATTERN: bool = True
    
    # Wzorce bullish reversal (dla long)
    BULLISH_PATTERNS: List[str] = field(default_factory=lambda: [
        "hammer",
        "inverted_hammer", 
        "bullish_engulfing",
        "morning_star",
        "piercing_line",
        "bullish_harami",
        "tweezer_bottom",
        "dragonfly_doji"
    ])
    
    # Wzorce bearish reversal (dla short)
    BEARISH_PATTERNS: List[str] = field(default_factory=lambda: [
        "shooting_star",
        "hanging_man",
        "bearish_engulfing",
        "evening_star",
        "dark_cloud_cover",
        "bearish_harami",
        "tweezer_top",
        "gravestone_doji"
    ])
    
    # =========================================================================
    # ORDER FLOW - WYŁĄCZONE (Forex nie ma publicznych danych order flow)
    # =========================================================================
    REQUIRE_ORDER_FLOW: bool = False  # TwelveData nie dostarcza order flow
    
    # Delta - różnica między buy i sell volume
    DELTA_POSITIVE_THRESHOLD: float = 0.0  # Pozytywne delta dla long
    DELTA_STRONG_THRESHOLD: float = 0.3  # 30% przewaga = silne
    
    # Absorption - duże zlecenia pochłaniające presję
    REQUIRE_ABSORPTION: bool = True
    ABSORPTION_THRESHOLD: float = 0.15  # 15% volume jako absorption
    
    # Stacked Bid/Ask Imbalance
    REQUIRE_STACKED_IMBALANCE: bool = True
    IMBALANCE_THRESHOLD: float = 0.25  # 25% przewaga = imbalance
    IMBALANCE_STRONG_THRESHOLD: float = 0.40  # 40% = silny imbalance
    
    # =========================================================================
    # TREND FOLLOWING vs MEAN-REVERSION - KLUCZOWE ROZRÓŻNIENIE
    # =========================================================================
    
    # Pary dozwolone dla TREND FOLLOWING (silne, czyste trendy)
    TREND_FOLLOWING_PAIRS: Set[str] = field(default_factory=lambda: {
        "USD/JPY", "USDJPY", "usdjpy",
        "USD/PLN", "USDPLN", "usdpln"
    })
    
    # Wszystkie inne pary = MEAN-REVERSION (counter-trend przy ekstremach RSI)
    # Np: EUR/USD, EUR/CHF, AUD/NZD, GBP/USD, etc.
    
    # Tryb domyślny dla par nie wymienionych wyżej
    DEFAULT_MODE: TradingMode = TradingMode.MEAN_REVERSION
    
    # Wymagania dla Trend Following:
    # - EMA i MACD muszą wskazywać SILNY trend
    TREND_FOLLOWING_EMA_SEPARATION_PCT: float = 0.1  # EMA8 musi być 0.1% od EMA21
    TREND_FOLLOWING_MACD_THRESHOLD: float = 0.0  # Histogram musi być dodatni/ujemny
    
    # Wymagania dla Mean-Reversion:
    # - RSI musi być w ekstremalnych poziomach (oversold/overbought)
    # - Rynek musi być w ranging (nie silny trend)
    MEAN_REVERSION_RSI_EXTREME: bool = True  # Wymagaj ekstremalnych poziomów RSI
    
    # =========================================================================
    # ZARZĄDZANIE POZYCJĄ (RISK MANAGEMENT)
    # =========================================================================
    
    # Stop Loss
    SL_PIPS_MIN: float = 5.0  # Minimum 5 pipsów
    SL_PIPS_MAX: float = 15.0  # Maximum 15 pipsów
    SL_BELOW_PATTERN_BUFFER: float = 2.0  # Dodatkowy buffer pod low patternu
    
    # Take Profit
    TP_PIPS_MIN: float = 10.0  # Minimum 10 pipsów
    TP_PIPS_MAX: float = 30.0  # Maximum 30 pipsów
    TP_RR_MINIMUM: float = 1.5  # Minimum R:R 1:1.5
    TP_RR_OPTIMAL: float = 2.0  # Optymalny R:R 1:2
    
    # Wyjście dodatkowe
    EXIT_ON_DELTA_REVERSAL: bool = True  # Wyjdź przy odwróceniu delta
    EXIT_ON_RSI_CENTERLINE: bool = True  # Wyjdź gdy RSI > 50 (po long)
    EXIT_ON_VOLUME_FADE: bool = True  # Wyjdź przy spadku wolumenu
    
    # Risk per trade
    RISK_PER_TRADE_PCT: float = 0.5  # 0.5-1% na transakcję
    MAX_RISK_PER_TRADE_PCT: float = 1.0  # Maksymalnie 1%
    
    # =========================================================================
    # SESJE HANDLOWE (NAJLEPSZE WYNIKI)
    # =========================================================================
    OPTIMAL_SESSIONS: List[str] = field(default_factory=lambda: [
        "london",      # Sesja londyńska (08:00-17:00 GMT)
        "new_york"     # Sesja nowojorska (13:00-22:00 GMT)
    ])
    
    # Godziny do unikania (UTC)
    AVOID_HOURS_UTC: List[int] = field(default_factory=lambda: [
        0, 1, 2, 3, 4, 5,  # Późna sesja azjatycka / martwe godziny
        22, 23  # Koniec sesji NY
    ])
    
    TRADE_ASIAN_SESSION: bool = False  # Sesja azjatycka często thin market
    
    # =========================================================================
    # WALIDACJA SYGNAŁU - WSZYSTKO MUSI BYĆ SPEŁNIONE
    # =========================================================================
    # Te flagi kontrolują które warunki są OBOWIĄZKOWE
    ALL_CONDITIONS_REQUIRED: bool = True  # Master switch - wszystko obowiązkowe
    
    REQUIRE_RSI_EXTREME: bool = True
    REQUIRE_CANDLESTICK_PATTERN: bool = True
    REQUIRE_EMA_ALIGNMENT: bool = True
    REQUIRE_MACD_CONFIRMATION: bool = True
    REQUIRE_VOLUME_FILTER: bool = True
    REQUIRE_ORDER_FLOW_CONFIRMATION: bool = False  # Forex nie ma order flow
    REQUIRE_SESSION_FILTER: bool = True
    
    # =========================================================================
    # DODATKOWE FILTRY
    # =========================================================================
    # Minimum czasu między sygnałami (anti-spam)
    MIN_SIGNAL_INTERVAL_SECONDS: int = 180  # 3 minuty
    
    # Maximum consecutive losses przed przerwą
    MAX_CONSECUTIVE_LOSSES: int = 3
    PAUSE_AFTER_LOSSES_MINUTES: int = 30
    
    # Broker/spread requirements
    MAX_SPREAD_PIPS: float = 2.0  # Maksymalny spread dla wejścia
    REQUIRE_LOW_SPREAD: bool = True
    
    # =========================================================================
    # SCORING SYSTEM (opcjonalnie, dla rankingu sygnałów)
    # =========================================================================
    SCORE_RSI_EXTREME: int = 3  # RSI w ekstremalnych poziomach
    SCORE_CANDLESTICK_STRONG: int = 3  # Silny pattern (engulfing, star)
    SCORE_CANDLESTICK_BASIC: int = 2  # Podstawowy pattern (hammer)
    SCORE_EMA_ALIGNED: int = 2  # EMA alignment
    SCORE_MACD_STRONG: int = 2  # Silne MACD momentum
    SCORE_VOLUME_HIGH: int = 2  # Volume > 200% średniej
    SCORE_ORDER_FLOW_STRONG: int = 3  # Silny order flow
    SCORE_SESSION_OPTIMAL: int = 1  # Optymalna sesja
    
    MIN_SCORE_FOR_ENTRY: int = 8  # Minimum score do wejścia (obniżone z 15)
    HIGH_CONFIDENCE_SCORE: int = 15  # Wysoka pewność
    
    # =========================================================================
    # LOGGING
    # =========================================================================
    LOG_LEVEL: str = "INFO"
    LOG_DETAILED_REJECTION: bool = True  # Loguj szczegóły odrzuconych sygnałów
    LOG_ALL_CONDITIONS: bool = True  # Loguj stan wszystkich warunków
    
    def get_trading_mode(self, pair: str) -> TradingMode:
        """
        Określ tryb handlu dla danej pary
        
        Args:
            pair: Nazwa pary walutowej
            
        Returns:
            TradingMode.TREND_FOLLOWING lub TradingMode.MEAN_REVERSION
        """
        # Normalizuj nazwę pary
        normalized = pair.upper().replace("/", "").replace("_", "")
        
        for tf_pair in self.TREND_FOLLOWING_PAIRS:
            if normalized == tf_pair.upper().replace("/", "").replace("_", ""):
                return TradingMode.TREND_FOLLOWING
        
        return TradingMode.MEAN_REVERSION
    
    def get_macd_settings(self) -> tuple:
        """Zwróć ustawienia MACD (fast, slow, signal)"""
        if self.USE_FAST_MACD:
            return (self.MACD_FAST_SCALPING, self.MACD_SLOW_SCALPING, self.MACD_SIGNAL_SCALPING)
        return (self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL)
    
    def get_rsi_thresholds(self, aggressive: bool = True) -> tuple:
        """
        Zwróć progi RSI (oversold, overbought)
        
        Args:
            aggressive: True = 5/95, False = 10/90 lub 20/80
        """
        if aggressive:
            return (self.RSI_OVERSOLD_AGGRESSIVE, self.RSI_OVERBOUGHT_AGGRESSIVE)
        return (self.RSI_OVERSOLD, self.RSI_OVERBOUGHT)


# Singleton instance
settings = ScalpingSettings()
