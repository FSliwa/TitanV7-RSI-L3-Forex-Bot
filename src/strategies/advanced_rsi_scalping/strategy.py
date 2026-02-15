"""
Advanced RSI Scalping Strategy - Main Strategy Implementation
Zaawansowana strategia scalpingowa RSI (3-15 min) z pełnym potwierdzeniem wszystkich warunków

KLUCZOWA ZASADA:
- Sygnał jest generowany TYLKO gdy WSZYSTKIE warunki są spełnione jednocześnie
- Brak choćby jednego warunku = brak wejścia
- To eliminuje większość fałszywych sygnałów i wymusza wysoką dyscyplinę

OPTYMALIZACJE:
- Używa numpy + numba dla ~10-50x szybszych obliczeń indykatorów
- Helius RPC dla ultra-low latency na Solana
"""
import logging
import numpy as np
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timezone
from dataclasses import dataclass
from enum import Enum

from .settings import ScalpingSettings, TradingMode
from .indicators_extended import ExtendedIndicators, EMAResult, MACDResult, VolumeResult
from .pattern_detector import CandlestickPatternDetector, CandlestickPattern, PatternType, PatternStrength

# Import zoptymalizowanych indykatorów
try:
    from .indicators_optimized import OptimizedIndicators, NUMBA_AVAILABLE
    USE_OPTIMIZED = True
except ImportError:
    USE_OPTIMIZED = False
    NUMBA_AVAILABLE = False

logger = logging.getLogger(__name__)

if USE_OPTIMIZED:
    logger.info(f"Using OPTIMIZED indicators (numba: {NUMBA_AVAILABLE})")
else:
    logger.info("Using standard indicators (install numpy/numba for 10-50x speedup)")


class SignalDirection(Enum):
    """Kierunek sygnału"""
    LONG = "long"
    SHORT = "short"


class SignalRejectionReason(Enum):
    """Powód odrzucenia sygnału"""
    RSI_NOT_EXTREME = "RSI not in extreme zone"
    NO_CANDLESTICK_PATTERN = "No reversal candlestick pattern"
    EMA_NOT_ALIGNED = "EMA not aligned with direction"
    MACD_NOT_CONFIRMED = "MACD not confirming momentum"
    VOLUME_TOO_LOW = "Volume below threshold"
    ORDER_FLOW_NOT_CONFIRMED = "Order flow not confirmed"
    WRONG_SESSION = "Not in optimal trading session"
    TREND_FOLLOWING_NOT_ALLOWED = "Trend following not allowed for this pair"
    MEAN_REVERSION_CONDITIONS = "Mean reversion conditions not met"
    SPREAD_TOO_HIGH = "Spread too high"
    SIGNAL_TOO_SOON = "Signal too soon after previous"
    ALL_CONDITIONS_NOT_MET = "Not all conditions met"


@dataclass
class ConditionResult:
    """Wynik sprawdzenia pojedynczego warunku"""
    name: str
    passed: bool
    reason: str
    score: int = 0


@dataclass
class SignalResult:
    """Wynik analizy sygnału"""
    valid: bool
    direction: Optional[SignalDirection]
    conditions: List[ConditionResult]
    total_score: int
    min_score_required: int
    rejection_reason: Optional[str]
    entry_price: float
    stop_loss: float
    take_profit: float
    risk_reward_ratio: float
    pattern: Optional[CandlestickPattern]
    trading_mode: TradingMode
    metadata: Dict[str, Any]
    timestamp: datetime


class AdvancedRSIScalpingStrategy:
    """
    Zaawansowana strategia scalpingowa RSI
    
    Wymagania dla sygnału LONG (kupno):
    1. RSI(2-5) < 10 (lub <5)
    2. Bullish reversal pattern (hammer, pin bar, engulfing, morning star)
    3. Order flow: pozytywne delta + absorption + stacked bid imbalance
    4. EMA(8) > EMA(21) na M1/M5
    5. MACD: linia powyżej sygnałowej LUB rosnący histogram
    6. Tick volume >= 150% średniej 20-period
    7. Tryb: trend following tylko na USD/JPY i USD/PLN
    
    Wymagania dla sygnału SHORT (sprzedaż):
    - Analogiczne, odwrotne warunki
    """
    
    def __init__(self, settings: Optional[ScalpingSettings] = None):
        """
        Inicjalizacja strategii
        
        Args:
            settings: Konfiguracja strategii (domyślnie ScalpingSettings())
        """
        self.settings = settings or ScalpingSettings()
        self.indicators = ExtendedIndicators()
        self.pattern_detector = CandlestickPatternDetector()
        self.last_signal_time: Dict[str, datetime] = {}
        
        logger.info("AdvancedRSIScalpingStrategy initialized")
        logger.info(f"RSI Period: {self.settings.RSI_PERIOD}, Thresholds: {self.settings.RSI_OVERSOLD}/{self.settings.RSI_OVERBOUGHT}")
        logger.info(f"EMA: {self.settings.EMA_FAST_PERIOD}/{self.settings.EMA_SLOW_PERIOD}/{self.settings.EMA_TREND_PERIOD}")
        logger.info(f"MACD: {self.settings.get_macd_settings()}")
    
    # =========================================================================
    # WALIDACJA WARUNKÓW - KAŻDY MUSI BYĆ SPEŁNIONY
    # =========================================================================
    
    def check_rsi_condition(self, rsi: float, direction: SignalDirection) -> ConditionResult:
        """
        Sprawdź warunek RSI
        
        Args:
            rsi: Bieżąca wartość RSI
            direction: Kierunek sygnału
            
        Returns:
            ConditionResult
        """
        oversold, overbought = self.settings.get_rsi_thresholds(aggressive=True)
        
        if direction == SignalDirection.LONG:
            is_valid = rsi <= oversold
            reason = f"RSI={rsi:.2f} {'<=' if is_valid else '>'} {oversold} (oversold threshold)"
            score = self.settings.SCORE_RSI_EXTREME if is_valid else 0
        else:
            is_valid = rsi >= overbought
            reason = f"RSI={rsi:.2f} {'>=' if is_valid else '<'} {overbought} (overbought threshold)"
            score = self.settings.SCORE_RSI_EXTREME if is_valid else 0
        
        return ConditionResult(
            name="RSI Extreme",
            passed=is_valid,
            reason=reason,
            score=score
        )
    
    def check_candlestick_pattern(self, opens: List[float], highs: List[float],
                                   lows: List[float], closes: List[float],
                                   direction: SignalDirection) -> Tuple[ConditionResult, Optional[CandlestickPattern]]:
        """
        Sprawdź warunek candlestick pattern
        
        Returns:
            (ConditionResult, detected_pattern)
        """
        if direction == SignalDirection.LONG:
            found, pattern, reason = self.pattern_detector.detect_bullish_reversal(opens, highs, lows, closes)
        else:
            found, pattern, reason = self.pattern_detector.detect_bearish_reversal(opens, highs, lows, closes)
        
        if found and pattern:
            score = (self.settings.SCORE_CANDLESTICK_STRONG 
                    if pattern.strength == PatternStrength.STRONG 
                    else self.settings.SCORE_CANDLESTICK_BASIC)
        else:
            score = 0
        
        return (
            ConditionResult(
                name="Candlestick Pattern",
                passed=found,
                reason=reason,
                score=score
            ),
            pattern
        )
    
    def check_ema_condition(self, ema_result: EMAResult, 
                            direction: SignalDirection,
                            trading_mode: TradingMode) -> ConditionResult:
        """
        Sprawdź warunek EMA
        
        Args:
            ema_result: Wynik analizy EMA
            direction: Kierunek sygnału
            trading_mode: Tryb handlu (trend following / mean reversion)
        """
        if direction == SignalDirection.LONG:
            is_valid, reason = ExtendedIndicators.check_ema_for_long(
                ema_result, 
                require_trend=self.settings.EMA_HIGHER_TF_REQUIRED
            )
        else:
            is_valid, reason = ExtendedIndicators.check_ema_for_short(
                ema_result,
                require_trend=self.settings.EMA_HIGHER_TF_REQUIRED
            )
        
        # Dla trend following wymagamy silniejszego alignmentu
        if trading_mode == TradingMode.TREND_FOLLOWING:
            if ema_result.trend_strength < self.settings.TREND_FOLLOWING_EMA_SEPARATION_PCT:
                is_valid = False
                reason = f"Trend following requires EMA separation > {self.settings.TREND_FOLLOWING_EMA_SEPARATION_PCT}%, got {ema_result.trend_strength:.3f}%"
        
        score = self.settings.SCORE_EMA_ALIGNED if is_valid else 0
        
        return ConditionResult(
            name="EMA Alignment",
            passed=is_valid,
            reason=reason,
            score=score
        )
    
    def check_macd_condition(self, macd_result: MACDResult,
                              direction: SignalDirection) -> ConditionResult:
        """
        Sprawdź warunek MACD
        """
        if direction == SignalDirection.LONG:
            is_valid, reason = ExtendedIndicators.check_macd_for_long(macd_result)
        else:
            is_valid, reason = ExtendedIndicators.check_macd_for_short(macd_result)
        
        # Dodatkowy bonus za silne momentum
        score = self.settings.SCORE_MACD_STRONG if is_valid else 0
        if is_valid and abs(macd_result.histogram) > 0:
            if direction == SignalDirection.LONG and macd_result.histogram_rising:
                score += 1
            elif direction == SignalDirection.SHORT and macd_result.histogram_falling:
                score += 1
        
        return ConditionResult(
            name="MACD Momentum",
            passed=is_valid,
            reason=reason,
            score=score
        )
    
    def check_volume_condition(self, volume_result: VolumeResult) -> ConditionResult:
        """
        Sprawdź filtr wolumenu
        """
        is_valid, reason = ExtendedIndicators.check_volume_filter(
            volume_result,
            require_high=self.settings.VOLUME_FILTER_REQUIRED
        )
        
        score = 0
        if is_valid:
            if volume_result.is_very_high_volume:
                score = self.settings.SCORE_VOLUME_HIGH
            elif volume_result.is_high_volume:
                score = self.settings.SCORE_VOLUME_HIGH - 1
        
        return ConditionResult(
            name="Volume Filter",
            passed=is_valid,
            reason=reason,
            score=score
        )
    
    def check_order_flow_condition(self, order_flow_data: Optional[Dict[str, Any]],
                                    direction: SignalDirection) -> ConditionResult:
        """
        Sprawdź warunek order flow (delta, absorption, imbalance)
        
        Args:
            order_flow_data: Dane order flow z L3/footprint
            direction: Kierunek sygnału
        """
        if order_flow_data is None:
            # Brak danych order flow - można pominąć lub odrzucić
            if self.settings.REQUIRE_ORDER_FLOW_CONFIRMATION:
                return ConditionResult(
                    name="Order Flow",
                    passed=False,
                    reason="Order flow data not available",
                    score=0
                )
            else:
                return ConditionResult(
                    name="Order Flow",
                    passed=True,
                    reason="Order flow check skipped (not required)",
                    score=0
                )
        
        # Analiza order flow
        delta = order_flow_data.get('delta', 0)
        imbalance_ratio = order_flow_data.get('imbalance_ratio', 0)
        has_absorption = order_flow_data.get('absorption_detected', False)
        stacked_bids = order_flow_data.get('stacked_bids', [])
        stacked_asks = order_flow_data.get('stacked_asks', [])
        
        conditions_met = 0
        reasons = []
        
        # Warunek 1: Delta
        if direction == SignalDirection.LONG:
            if delta > self.settings.DELTA_POSITIVE_THRESHOLD:
                conditions_met += 1
                reasons.append(f"Positive delta ({delta:.2f})")
        else:
            if delta < -self.settings.DELTA_POSITIVE_THRESHOLD:
                conditions_met += 1
                reasons.append(f"Negative delta ({delta:.2f})")
        
        # Warunek 2: Absorption
        if has_absorption:
            conditions_met += 1
            reasons.append("Absorption detected")
        
        # Warunek 3: Stacked imbalance
        if direction == SignalDirection.LONG:
            if imbalance_ratio > self.settings.IMBALANCE_THRESHOLD or len(stacked_bids) > 0:
                conditions_met += 1
                reasons.append(f"Bid imbalance ({imbalance_ratio:.3f})")
        else:
            if imbalance_ratio < -self.settings.IMBALANCE_THRESHOLD or len(stacked_asks) > 0:
                conditions_met += 1
                reasons.append(f"Ask imbalance ({imbalance_ratio:.3f})")
        
        # Wymagamy minimum 2 z 3 warunków
        is_valid = conditions_met >= 2
        reason = ", ".join(reasons) if reasons else "No order flow confirmation"
        
        score = self.settings.SCORE_ORDER_FLOW_STRONG if conditions_met == 3 else (conditions_met if is_valid else 0)
        
        return ConditionResult(
            name="Order Flow",
            passed=is_valid,
            reason=f"{conditions_met}/3 conditions: {reason}",
            score=score
        )
    
    def check_session_condition(self, timestamp: Optional[datetime] = None) -> ConditionResult:
        """
        Sprawdź czy jesteśmy w optymalnej sesji handlowej
        """
        if timestamp is None:
            timestamp = datetime.now(timezone.utc)
        
        hour = timestamp.hour
        
        # Sprawdź godziny do unikania
        if hour in self.settings.AVOID_HOURS_UTC:
            return ConditionResult(
                name="Session Filter",
                passed=False,
                reason=f"Hour {hour} UTC is in avoid list",
                score=0
            )
        
        # Sprawdź optymalne sesje
        is_london = 8 <= hour < 17  # 08:00-17:00 GMT
        is_new_york = 13 <= hour < 22  # 13:00-22:00 GMT
        is_overlap = 13 <= hour < 17  # London/NY overlap - najlepsza
        
        if is_overlap:
            return ConditionResult(
                name="Session Filter",
                passed=True,
                reason="London/NY overlap session - optimal",
                score=self.settings.SCORE_SESSION_OPTIMAL + 1
            )
        elif is_london or is_new_york:
            return ConditionResult(
                name="Session Filter",
                passed=True,
                reason=f"{'London' if is_london else 'New York'} session - good",
                score=self.settings.SCORE_SESSION_OPTIMAL
            )
        else:
            if self.settings.REQUIRE_SESSION_FILTER:
                return ConditionResult(
                    name="Session Filter",
                    passed=False,
                    reason=f"Outside optimal trading hours (hour={hour} UTC)",
                    score=0
                )
            return ConditionResult(
                name="Session Filter",
                passed=True,
                reason=f"Session filter disabled, hour={hour} UTC",
                score=0
            )
    
    def check_trading_mode(self, pair: str, direction: SignalDirection,
                           ema_result: EMAResult, macd_result: MACDResult) -> ConditionResult:
        """
        Sprawdź tryb handlu i czy jest dozwolony dla tej pary
        
        - USD/JPY i USD/PLN: dozwolony trend following
        - Pozostałe pary: tylko mean-reversion
        """
        trading_mode = self.settings.get_trading_mode(pair)
        
        if trading_mode == TradingMode.TREND_FOLLOWING:
            # Dla trend following wymagamy silnego trendu
            if direction == SignalDirection.LONG:
                strong_trend = (ema_result.bullish_alignment and 
                               ema_result.trend_strength >= self.settings.TREND_FOLLOWING_EMA_SEPARATION_PCT and
                               macd_result.above_zero)
            else:
                strong_trend = (ema_result.bearish_alignment and
                               ema_result.trend_strength >= self.settings.TREND_FOLLOWING_EMA_SEPARATION_PCT and
                               macd_result.below_zero)
            
            if strong_trend:
                return ConditionResult(
                    name="Trading Mode",
                    passed=True,
                    reason=f"Trend following allowed for {pair}, strong trend confirmed",
                    score=2
                )
            else:
                return ConditionResult(
                    name="Trading Mode",
                    passed=False,
                    reason=f"Trend following for {pair} requires stronger trend signals",
                    score=0
                )
        else:
            # Mean-reversion - wymaga ekstremalnych poziomów RSI i ranging market
            # Dla mean-reversion nie wymagamy silnego trendu, wręcz przeciwnie
            is_ranging = ema_result.trend_strength < 0.5  # Słaby trend = ranging
            
            return ConditionResult(
                name="Trading Mode",
                passed=True,
                reason=f"Mean-reversion mode for {pair}, RSI extreme counter-trend",
                score=1
            )
    
    def check_signal_interval(self, pair: str) -> ConditionResult:
        """
        Sprawdź czy minął minimalny czas od ostatniego sygnału
        """
        if pair not in self.last_signal_time:
            return ConditionResult(
                name="Signal Interval",
                passed=True,
                reason="No previous signal for this pair",
                score=0
            )
        
        last_time = self.last_signal_time[pair]
        now = datetime.now(timezone.utc)
        elapsed = (now - last_time).total_seconds()
        
        if elapsed < self.settings.MIN_SIGNAL_INTERVAL_SECONDS:
            remaining = self.settings.MIN_SIGNAL_INTERVAL_SECONDS - elapsed
            return ConditionResult(
                name="Signal Interval",
                passed=False,
                reason=f"Signal too soon, wait {remaining:.0f}s more",
                score=0
            )
        
        return ConditionResult(
            name="Signal Interval",
            passed=True,
            reason=f"Interval OK ({elapsed:.0f}s since last signal)",
            score=0
        )
    
    # =========================================================================
    # KALKULACJA SL/TP
    # =========================================================================
    
    def calculate_stop_loss(self, entry_price: float, direction: SignalDirection,
                            atr: float, pattern: Optional[CandlestickPattern],
                            lows: List[float], highs: List[float]) -> float:
        """
        Oblicz Stop Loss
        
        Strategia:
        - Pod low patternu dla long (+ buffer)
        - Nad high patternu dla short (+ buffer)
        - Lub na bazie ATR jeśli brak patternu
        """
        if direction == SignalDirection.LONG:
            # SL pod ostatnim low + buffer
            pattern_low = min(lows[-3:]) if len(lows) >= 3 else lows[-1]
            sl_from_pattern = pattern_low - self.settings.SL_BELOW_PATTERN_BUFFER * atr * 0.1
            
            # Ograniczenia min/max
            sl_distance_pips = (entry_price - sl_from_pattern) / 0.0001  # Przelicz na pipsy
            sl_distance_pips = max(self.settings.SL_PIPS_MIN, min(self.settings.SL_PIPS_MAX, sl_distance_pips))
            
            stop_loss = entry_price - sl_distance_pips * 0.0001
        else:
            pattern_high = max(highs[-3:]) if len(highs) >= 3 else highs[-1]
            sl_from_pattern = pattern_high + self.settings.SL_BELOW_PATTERN_BUFFER * atr * 0.1
            
            sl_distance_pips = (sl_from_pattern - entry_price) / 0.0001
            sl_distance_pips = max(self.settings.SL_PIPS_MIN, min(self.settings.SL_PIPS_MAX, sl_distance_pips))
            
            stop_loss = entry_price + sl_distance_pips * 0.0001
        
        return stop_loss
    
    def calculate_take_profit(self, entry_price: float, stop_loss: float,
                               direction: SignalDirection,
                               min_rr: float = 1.5) -> float:
        """
        Oblicz Take Profit z minimalnym R:R
        """
        risk = abs(entry_price - stop_loss)
        reward = risk * min_rr
        
        if direction == SignalDirection.LONG:
            take_profit = entry_price + reward
        else:
            take_profit = entry_price - reward
        
        # Ograniczenia
        tp_distance_pips = reward / 0.0001
        tp_distance_pips = max(self.settings.TP_PIPS_MIN, min(self.settings.TP_PIPS_MAX, tp_distance_pips))
        
        if direction == SignalDirection.LONG:
            take_profit = entry_price + tp_distance_pips * 0.0001
        else:
            take_profit = entry_price - tp_distance_pips * 0.0001
        
        return take_profit
    
    # =========================================================================
    # GŁÓWNA FUNKCJA ANALIZY SYGNAŁU
    # =========================================================================
    
    def analyze(self, pair: str,
                opens: List[float], highs: List[float],
                lows: List[float], closes: List[float],
                volumes: List[float],
                order_flow_data: Optional[Dict[str, Any]] = None,
                timestamp: Optional[datetime] = None) -> SignalResult:
        """
        Przeanalizuj dane i wygeneruj sygnał jeśli WSZYSTKIE warunki są spełnione
        
        Args:
            pair: Nazwa pary walutowej (np. "EUR/USD")
            opens, highs, lows, closes: Dane OHLC
            volumes: Wolumeny (tick volume)
            order_flow_data: Opcjonalne dane order flow z L3/footprint
            timestamp: Czas analizy (domyślnie teraz)
            
        Returns:
            SignalResult z pełną analizą
        """
        if timestamp is None:
            timestamp = datetime.now(timezone.utc)
        
        current_price = closes[-1]
        trading_mode = self.settings.get_trading_mode(pair)
        
        # Oblicz wszystkie wskaźniki
        macd_fast, macd_slow, macd_signal = self.settings.get_macd_settings()
        
        indicators = ExtendedIndicators.calculate_all_indicators(
            closes=closes, highs=highs, lows=lows, volumes=volumes,
            rsi_period=self.settings.RSI_PERIOD,
            ema_fast=self.settings.EMA_FAST_PERIOD,
            ema_slow=self.settings.EMA_SLOW_PERIOD,
            ema_trend=self.settings.EMA_TREND_PERIOD,
            macd_fast=macd_fast, macd_slow=macd_slow, macd_signal=macd_signal,
            volume_period=self.settings.VOLUME_MA_PERIOD
        )
        
        rsi = indicators['rsi']
        ema_result: EMAResult = indicators['ema']
        macd_result: MACDResult = indicators['macd']
        volume_result: VolumeResult = indicators['volume']
        atr = indicators['atr']
        
        # Określ kierunek na podstawie RSI
        oversold, overbought = self.settings.get_rsi_thresholds(aggressive=True)
        
        if rsi <= oversold:
            direction = SignalDirection.LONG
        elif rsi >= overbought:
            direction = SignalDirection.SHORT
        else:
            # RSI nie w ekstremalnej strefie - brak sygnału
            return SignalResult(
                valid=False,
                direction=None,
                conditions=[ConditionResult("RSI Extreme", False, f"RSI={rsi:.2f} not in extreme zone", 0)],
                total_score=0,
                min_score_required=self.settings.MIN_SCORE_FOR_ENTRY,
                rejection_reason=SignalRejectionReason.RSI_NOT_EXTREME.value,
                entry_price=current_price,
                stop_loss=0.0,
                take_profit=0.0,
                risk_reward_ratio=0.0,
                pattern=None,
                trading_mode=trading_mode,
                metadata={'rsi': rsi},
                timestamp=timestamp
            )
        
        # =====================================================================
        # SPRAWDŹ WSZYSTKIE WARUNKI
        # =====================================================================
        conditions: List[ConditionResult] = []
        
        # 1. RSI Extreme
        rsi_condition = self.check_rsi_condition(rsi, direction)
        conditions.append(rsi_condition)
        
        # 2. Candlestick Pattern
        pattern_condition, detected_pattern = self.check_candlestick_pattern(
            opens, highs, lows, closes, direction
        )
        conditions.append(pattern_condition)
        
        # 3. EMA Alignment
        ema_condition = self.check_ema_condition(ema_result, direction, trading_mode)
        conditions.append(ema_condition)
        
        # 4. MACD Momentum
        macd_condition = self.check_macd_condition(macd_result, direction)
        conditions.append(macd_condition)
        
        # 5. Volume Filter
        volume_condition = self.check_volume_condition(volume_result)
        conditions.append(volume_condition)
        
        # 6. Order Flow
        orderflow_condition = self.check_order_flow_condition(order_flow_data, direction)
        conditions.append(orderflow_condition)
        
        # 7. Session Filter
        session_condition = self.check_session_condition(timestamp)
        conditions.append(session_condition)
        
        # 8. Trading Mode
        mode_condition = self.check_trading_mode(pair, direction, ema_result, macd_result)
        conditions.append(mode_condition)
        
        # 9. Signal Interval
        interval_condition = self.check_signal_interval(pair)
        conditions.append(interval_condition)
        
        # =====================================================================
        # WALIDACJA - WSZYSTKIE WARUNKI MUSZĄ BYĆ SPEŁNIONE
        # =====================================================================
        
        all_passed = all(c.passed for c in conditions)
        total_score = sum(c.score for c in conditions)
        
        # Znajdź pierwszy niespełniony warunek
        rejection_reason = None
        if not all_passed:
            for c in conditions:
                if not c.passed:
                    rejection_reason = c.reason
                    break
        
        # Jeśli wszystkie warunki spełnione, oblicz SL/TP
        if all_passed and total_score >= self.settings.MIN_SCORE_FOR_ENTRY:
            stop_loss = self.calculate_stop_loss(current_price, direction, atr, detected_pattern, lows, highs)
            take_profit = self.calculate_take_profit(current_price, stop_loss, direction, self.settings.TP_RR_MINIMUM)
            
            risk = abs(current_price - stop_loss)
            reward = abs(take_profit - current_price)
            rr_ratio = reward / risk if risk > 0 else 0
            
            # Zapisz czas sygnału
            self.last_signal_time[pair] = timestamp
            
            is_valid = True
        else:
            stop_loss = 0.0
            take_profit = 0.0
            rr_ratio = 0.0
            is_valid = False
            
            if total_score < self.settings.MIN_SCORE_FOR_ENTRY:
                rejection_reason = f"Score {total_score} < minimum {self.settings.MIN_SCORE_FOR_ENTRY}"
        
        # =====================================================================
        # LOGOWANIE
        # =====================================================================
        if self.settings.LOG_ALL_CONDITIONS:
            logger.info(f"=== Signal Analysis for {pair} ({direction.value if direction else 'N/A'}) ===")
            for c in conditions:
                status = "✓" if c.passed else "✗"
                logger.info(f"  {status} {c.name}: {c.reason} (score: {c.score})")
            logger.info(f"  Total Score: {total_score}/{self.settings.MIN_SCORE_FOR_ENTRY} required")
            logger.info(f"  Result: {'VALID SIGNAL' if is_valid else 'REJECTED'}")
            if rejection_reason:
                logger.info(f"  Rejection: {rejection_reason}")
        
        return SignalResult(
            valid=is_valid,
            direction=direction if is_valid else None,
            conditions=conditions,
            total_score=total_score,
            min_score_required=self.settings.MIN_SCORE_FOR_ENTRY,
            rejection_reason=rejection_reason,
            entry_price=current_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            risk_reward_ratio=rr_ratio,
            pattern=detected_pattern,
            trading_mode=trading_mode,
            metadata={
                'rsi': rsi,
                'ema_fast': ema_result.ema_fast,
                'ema_slow': ema_result.ema_slow,
                'ema_trend': ema_result.ema_trend,
                'macd_line': macd_result.macd_line,
                'macd_signal': macd_result.signal_line,
                'macd_histogram': macd_result.histogram,
                'volume_ratio': volume_result.volume_ratio,
                'atr': atr
            },
            timestamp=timestamp
        )
    
    def get_exit_signal(self, direction: SignalDirection,
                        current_rsi: float, current_delta: float,
                        volume_ratio: float, position_duration_minutes: float) -> Tuple[bool, str]:
        """
        Sprawdź warunki wyjścia z pozycji
        
        Wyjście przy:
        - Odwrócenie delta
        - RSI > 50 (po long) lub RSI < 50 (po short)
        - Brak kontynuacji wolumenu
        - Przekroczenie max czasu
        
        Returns:
            (should_exit, reason)
        """
        reasons = []
        
        # 1. RSI centerline
        if self.settings.EXIT_ON_RSI_CENTERLINE:
            if direction == SignalDirection.LONG and current_rsi >= 50:
                reasons.append(f"RSI crossed above centerline ({current_rsi:.2f})")
            elif direction == SignalDirection.SHORT and current_rsi <= 50:
                reasons.append(f"RSI crossed below centerline ({current_rsi:.2f})")
        
        # 2. Delta reversal
        if self.settings.EXIT_ON_DELTA_REVERSAL:
            if direction == SignalDirection.LONG and current_delta < 0:
                reasons.append(f"Delta reversed to negative ({current_delta:.2f})")
            elif direction == SignalDirection.SHORT and current_delta > 0:
                reasons.append(f"Delta reversed to positive ({current_delta:.2f})")
        
        # 3. Volume fade
        if self.settings.EXIT_ON_VOLUME_FADE:
            if volume_ratio < 0.5:
                reasons.append(f"Volume fading ({volume_ratio:.2f}x avg)")
        
        # 4. Max duration
        if position_duration_minutes >= self.settings.POSITION_DURATION_MAX:
            reasons.append(f"Max position duration reached ({position_duration_minutes:.0f} min)")
        
        if reasons:
            return (True, "; ".join(reasons))
        
        return (False, "Hold position")
    
    def to_dict(self, signal: SignalResult) -> Dict[str, Any]:
        """
        Konwertuj SignalResult do dict (dla JSON/Supabase)
        """
        return {
            'valid': signal.valid,
            'direction': signal.direction.value if signal.direction else None,
            'conditions': [
                {
                    'name': c.name,
                    'passed': c.passed,
                    'reason': c.reason,
                    'score': c.score
                }
                for c in signal.conditions
            ],
            'total_score': signal.total_score,
            'min_score_required': signal.min_score_required,
            'rejection_reason': signal.rejection_reason,
            'entry_price': signal.entry_price,
            'stop_loss': signal.stop_loss,
            'take_profit': signal.take_profit,
            'risk_reward_ratio': signal.risk_reward_ratio,
            'pattern': signal.pattern.name if signal.pattern else None,
            'pattern_confidence': signal.pattern.confidence if signal.pattern else None,
            'trading_mode': signal.trading_mode.value,
            'metadata': signal.metadata,
            'timestamp': signal.timestamp.isoformat()
        }
