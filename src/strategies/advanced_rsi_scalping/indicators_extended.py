"""
Extended Technical Indicators for Advanced RSI Scalping Strategy
EMA, MACD, Volume Analysis z pełnym zestawem funkcji
"""
import logging
from typing import List, Dict, Any, Tuple, Optional
import numpy as np
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class MACDResult:
    """Wynik obliczeń MACD"""
    macd_line: float
    signal_line: float
    histogram: float
    histogram_rising: bool
    histogram_falling: bool
    bullish_crossover: bool
    bearish_crossover: bool
    above_zero: bool
    below_zero: bool


@dataclass 
class EMAResult:
    """Wynik obliczeń EMA"""
    ema_fast: float
    ema_slow: float
    ema_trend: Optional[float]
    bullish_alignment: bool  # EMA fast > EMA slow
    bearish_alignment: bool  # EMA fast < EMA slow
    price_above_ema: bool
    price_below_ema: bool
    trend_strength: float  # Odległość między EMA jako %


@dataclass
class VolumeResult:
    """Wynik analizy wolumenu"""
    current_volume: float
    average_volume: float
    volume_ratio: float
    is_high_volume: bool  # > 150% średniej
    is_very_high_volume: bool  # > 200% średniej
    is_low_volume: bool  # < 50% średniej
    tick_volume_valid: bool


class ExtendedIndicators:
    """
    Rozszerzony kalkulator wskaźników technicznych
    dla zaawansowanej strategii RSI Scalping
    """
    
    # =========================================================================
    # RSI - Względny Indeks Siły
    # =========================================================================
    
    @staticmethod
    def calculate_rsi(closes: List[float], period: int = 2) -> float:
        """
        Oblicz RSI z krótkim okresem (styl Connorsa)
        
        Args:
            closes: Lista cen zamknięcia
            period: Okres RSI (2-5, domyślnie 2)
            
        Returns:
            Wartość RSI (0-100)
        """
        if len(closes) < period + 1:
            return 50.0  # Neutral
        
        closes_array = np.array(closes)
        deltas = np.diff(closes_array)
        
        # Wilder's Smoothing Method
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        
        # Pierwsze wartości - Simple Moving Average
        avg_gain = np.mean(gains[:period])
        avg_loss = np.mean(losses[:period])
        
        # Pozostałe wartości - Exponential Moving Average (Wilder's)
        for i in range(period, len(gains)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return float(rsi)
    
    @staticmethod
    def is_rsi_oversold(rsi: float, threshold: float = 10.0) -> bool:
        """Sprawdź czy RSI jest w strefie oversold"""
        return rsi < threshold
    
    @staticmethod
    def is_rsi_overbought(rsi: float, threshold: float = 90.0) -> bool:
        """Sprawdź czy RSI jest w strefie overbought"""
        return rsi > threshold
    
    @staticmethod
    def is_rsi_extreme(rsi: float, oversold: float = 5.0, overbought: float = 95.0) -> Tuple[bool, str]:
        """
        Sprawdź czy RSI jest w ekstremalnych poziomach
        
        Returns:
            (is_extreme, direction) - direction = 'oversold', 'overbought', 'neutral'
        """
        if rsi <= oversold:
            return (True, 'oversold')
        elif rsi >= overbought:
            return (True, 'overbought')
        return (False, 'neutral')
    
    # =========================================================================
    # EMA - Exponential Moving Average
    # =========================================================================
    
    @staticmethod
    def calculate_ema(values: List[float], period: int) -> float:
        """
        Oblicz EMA (Exponential Moving Average)
        
        Args:
            values: Lista wartości (ceny zamknięcia)
            period: Okres EMA
            
        Returns:
            Wartość EMA
        """
        if len(values) < period:
            return float(np.mean(values)) if values else 0.0
        
        values_array = np.array(values)
        multiplier = 2 / (period + 1)
        
        # Rozpocznij od SMA
        ema = np.mean(values_array[:period])
        
        # Oblicz EMA dla pozostałych wartości
        for price in values_array[period:]:
            ema = (price - ema) * multiplier + ema
        
        return float(ema)
    
    @staticmethod
    def calculate_ema_series(values: List[float], period: int) -> List[float]:
        """
        Oblicz serię EMA dla wszystkich wartości
        
        Returns:
            Lista wartości EMA
        """
        if len(values) < period:
            return [float(np.mean(values))] * len(values) if values else []
        
        values_array = np.array(values)
        multiplier = 2 / (period + 1)
        
        ema_values = []
        ema = np.mean(values_array[:period])
        ema_values.extend([ema] * period)
        
        for price in values_array[period:]:
            ema = (price - ema) * multiplier + ema
            ema_values.append(ema)
        
        return ema_values
    
    @staticmethod
    def analyze_ema(closes: List[float], current_price: float,
                    fast_period: int = 8, slow_period: int = 21, 
                    trend_period: int = 50) -> EMAResult:
        """
        Pełna analiza EMA dla strategii
        
        Args:
            closes: Lista cen zamknięcia
            current_price: Bieżąca cena
            fast_period: Okres szybkiej EMA (domyślnie 8)
            slow_period: Okres wolnej EMA (domyślnie 21)
            trend_period: Okres EMA trendu (domyślnie 50)
            
        Returns:
            EMAResult z pełną analizą
        """
        ema_fast = ExtendedIndicators.calculate_ema(closes, fast_period)
        ema_slow = ExtendedIndicators.calculate_ema(closes, slow_period)
        
        ema_trend = None
        if len(closes) >= trend_period:
            ema_trend = ExtendedIndicators.calculate_ema(closes, trend_period)
        
        bullish_alignment = ema_fast > ema_slow
        bearish_alignment = ema_fast < ema_slow
        
        # Siła trendu jako % odległości między EMA
        if ema_slow != 0:
            trend_strength = abs((ema_fast - ema_slow) / ema_slow) * 100
        else:
            trend_strength = 0.0
        
        return EMAResult(
            ema_fast=ema_fast,
            ema_slow=ema_slow,
            ema_trend=ema_trend,
            bullish_alignment=bullish_alignment,
            bearish_alignment=bearish_alignment,
            price_above_ema=current_price > ema_slow,
            price_below_ema=current_price < ema_slow,
            trend_strength=trend_strength
        )
    
    @staticmethod
    def check_ema_for_long(ema_result: EMAResult, require_trend: bool = True) -> Tuple[bool, str]:
        """
        Sprawdź warunki EMA dla pozycji LONG
        
        Wymagania:
        - EMA(8) > EMA(21) (trend wzrostowy)
        - Opcjonalnie: cena > EMA(50) na wyższym TF
        
        Returns:
            (is_valid, reason)
        """
        if not ema_result.bullish_alignment:
            return (False, f"EMA bearish alignment (EMA8={ema_result.ema_fast:.4f} < EMA21={ema_result.ema_slow:.4f})")
        
        if require_trend and ema_result.ema_trend is not None:
            if ema_result.ema_fast < ema_result.ema_trend:
                return (False, f"Price below trend EMA50 ({ema_result.ema_trend:.4f})")
        
        return (True, f"EMA bullish alignment confirmed (EMA8={ema_result.ema_fast:.4f} > EMA21={ema_result.ema_slow:.4f})")
    
    @staticmethod
    def check_ema_for_short(ema_result: EMAResult, require_trend: bool = True) -> Tuple[bool, str]:
        """
        Sprawdź warunki EMA dla pozycji SHORT
        
        Wymagania:
        - EMA(8) < EMA(21) (trend spadkowy)
        - Opcjonalnie: cena < EMA(50) na wyższym TF
        
        Returns:
            (is_valid, reason)
        """
        if not ema_result.bearish_alignment:
            return (False, f"EMA bullish alignment (EMA8={ema_result.ema_fast:.4f} > EMA21={ema_result.ema_slow:.4f})")
        
        if require_trend and ema_result.ema_trend is not None:
            if ema_result.ema_fast > ema_result.ema_trend:
                return (False, f"Price above trend EMA50 ({ema_result.ema_trend:.4f})")
        
        return (True, f"EMA bearish alignment confirmed (EMA8={ema_result.ema_fast:.4f} < EMA21={ema_result.ema_slow:.4f})")
    
    # =========================================================================
    # MACD - Moving Average Convergence Divergence
    # =========================================================================
    
    @staticmethod
    def calculate_macd(closes: List[float], fast: int = 12, slow: int = 26, 
                       signal: int = 9) -> MACDResult:
        """
        Oblicz MACD z pełną analizą
        
        Args:
            closes: Lista cen zamknięcia
            fast: Okres szybkiej EMA (12 standardowe, 8 dla scalpingu)
            slow: Okres wolnej EMA (26 standardowe, 17 dla scalpingu)
            signal: Okres linii sygnału (9)
            
        Returns:
            MACDResult z pełną analizą
        """
        if len(closes) < slow + signal:
            return MACDResult(
                macd_line=0.0, signal_line=0.0, histogram=0.0,
                histogram_rising=False, histogram_falling=False,
                bullish_crossover=False, bearish_crossover=False,
                above_zero=False, below_zero=False
            )
        
        # Oblicz EMA dla MACD
        ema_fast = ExtendedIndicators.calculate_ema_series(closes, fast)
        ema_slow = ExtendedIndicators.calculate_ema_series(closes, slow)
        
        # MACD Line = EMA fast - EMA slow
        macd_line_series = [f - s for f, s in zip(ema_fast, ema_slow)]
        
        # Signal Line = EMA of MACD Line
        signal_line_series = ExtendedIndicators.calculate_ema_series(macd_line_series, signal)
        
        # Histogram = MACD Line - Signal Line
        histogram_series = [m - s for m, s in zip(macd_line_series, signal_line_series)]
        
        current_macd = macd_line_series[-1]
        current_signal = signal_line_series[-1]
        current_histogram = histogram_series[-1]
        
        # Sprawdź kierunek histogramu
        histogram_rising = False
        histogram_falling = False
        if len(histogram_series) >= 2:
            histogram_rising = histogram_series[-1] > histogram_series[-2]
            histogram_falling = histogram_series[-1] < histogram_series[-2]
        
        # Sprawdź crossovery
        bullish_crossover = False
        bearish_crossover = False
        if len(macd_line_series) >= 2 and len(signal_line_series) >= 2:
            prev_macd = macd_line_series[-2]
            prev_signal = signal_line_series[-2]
            
            bullish_crossover = prev_macd <= prev_signal and current_macd > current_signal
            bearish_crossover = prev_macd >= prev_signal and current_macd < current_signal
        
        return MACDResult(
            macd_line=current_macd,
            signal_line=current_signal,
            histogram=current_histogram,
            histogram_rising=histogram_rising,
            histogram_falling=histogram_falling,
            bullish_crossover=bullish_crossover,
            bearish_crossover=bearish_crossover,
            above_zero=current_macd > 0,
            below_zero=current_macd < 0
        )
    
    @staticmethod
    def check_macd_for_long(macd_result: MACDResult) -> Tuple[bool, str]:
        """
        Sprawdź warunki MACD dla pozycji LONG
        
        Wymagania (jedno z):
        - MACD > Signal (linia powyżej sygnałowej)
        - LUB histogram rośnie i jest > 0
        
        Returns:
            (is_valid, reason)
        """
        # Warunek 1: MACD > Signal
        if macd_result.macd_line > macd_result.signal_line:
            return (True, f"MACD above signal ({macd_result.macd_line:.6f} > {macd_result.signal_line:.6f})")
        
        # Warunek 2: Histogram rośnie i > 0
        if macd_result.histogram_rising and macd_result.histogram > 0:
            return (True, f"MACD histogram rising and positive ({macd_result.histogram:.6f})")
        
        # Warunek 3: Bullish crossover
        if macd_result.bullish_crossover:
            return (True, "MACD bullish crossover detected")
        
        return (False, f"MACD bearish (MACD={macd_result.macd_line:.6f} < Signal={macd_result.signal_line:.6f})")
    
    @staticmethod
    def check_macd_for_short(macd_result: MACDResult) -> Tuple[bool, str]:
        """
        Sprawdź warunki MACD dla pozycji SHORT
        
        Wymagania (jedno z):
        - MACD < Signal (linia poniżej sygnałowej)
        - LUB histogram spada i jest < 0
        
        Returns:
            (is_valid, reason)
        """
        # Warunek 1: MACD < Signal
        if macd_result.macd_line < macd_result.signal_line:
            return (True, f"MACD below signal ({macd_result.macd_line:.6f} < {macd_result.signal_line:.6f})")
        
        # Warunek 2: Histogram spada i < 0
        if macd_result.histogram_falling and macd_result.histogram < 0:
            return (True, f"MACD histogram falling and negative ({macd_result.histogram:.6f})")
        
        # Warunek 3: Bearish crossover
        if macd_result.bearish_crossover:
            return (True, "MACD bearish crossover detected")
        
        return (False, f"MACD bullish (MACD={macd_result.macd_line:.6f} > Signal={macd_result.signal_line:.6f})")
    
    # =========================================================================
    # VOLUME ANALYSIS
    # =========================================================================
    
    @staticmethod
    def analyze_volume(volumes: List[float], period: int = 20,
                       high_threshold: float = 1.5, 
                       very_high_threshold: float = 2.0,
                       min_absolute: int = 1000) -> VolumeResult:
        """
        Analiza wolumenu dla filtra
        
        Args:
            volumes: Lista wolumenów (tick volume na forex)
            period: Okres średniej (domyślnie 20)
            high_threshold: Próg wysokiego wolumenu (150% = 1.5)
            very_high_threshold: Próg bardzo wysokiego wolumenu (200% = 2.0)
            min_absolute: Minimalny wolumen bezwzględny
            
        Returns:
            VolumeResult z pełną analizą
        """
        if not volumes or len(volumes) < period + 1:
            return VolumeResult(
                current_volume=0.0, average_volume=0.0, volume_ratio=0.0,
                is_high_volume=False, is_very_high_volume=False,
                is_low_volume=True, tick_volume_valid=False
            )
        
        current_volume = volumes[-1]
        # Średnia z ostatnich N świec (bez bieżącej)
        average_volume = float(np.mean(volumes[-period-1:-1]))
        
        if average_volume == 0:
            volume_ratio = 0.0
        else:
            volume_ratio = current_volume / average_volume
        
        is_high_volume = volume_ratio >= high_threshold
        is_very_high_volume = volume_ratio >= very_high_threshold
        is_low_volume = volume_ratio < 0.5
        
        # Sprawdź czy wolumen przekracza minimum bezwzględne
        tick_volume_valid = current_volume >= min_absolute and is_high_volume
        
        return VolumeResult(
            current_volume=current_volume,
            average_volume=average_volume,
            volume_ratio=volume_ratio,
            is_high_volume=is_high_volume,
            is_very_high_volume=is_very_high_volume,
            is_low_volume=is_low_volume,
            tick_volume_valid=tick_volume_valid
        )
    
    @staticmethod
    def check_volume_filter(volume_result: VolumeResult, require_high: bool = True) -> Tuple[bool, str]:
        """
        Sprawdź filtr wolumenu
        
        Args:
            volume_result: Wynik analizy wolumenu
            require_high: Czy wymagać wysokiego wolumenu (>=150%)
            
        Returns:
            (is_valid, reason)
        """
        if volume_result.is_low_volume:
            return (False, f"Low volume ({volume_result.volume_ratio:.2f}x avg) - thin market, avoid")
        
        if require_high and not volume_result.is_high_volume:
            return (False, f"Volume below threshold ({volume_result.volume_ratio:.2f}x avg < 1.5x required)")
        
        if volume_result.is_very_high_volume:
            return (True, f"Very high volume ({volume_result.volume_ratio:.2f}x avg) - strong interest")
        
        if volume_result.is_high_volume:
            return (True, f"High volume ({volume_result.volume_ratio:.2f}x avg) - confirmed activity")
        
        return (True, f"Volume acceptable ({volume_result.volume_ratio:.2f}x avg)")
    
    # =========================================================================
    # ATR - Average True Range
    # =========================================================================
    
    @staticmethod
    def calculate_atr(highs: List[float], lows: List[float], 
                      closes: List[float], period: int = 14) -> float:
        """
        Oblicz ATR (Average True Range) dla SL/TP
        
        Args:
            highs: Lista high prices
            lows: Lista low prices
            closes: Lista close prices
            period: Okres ATR (domyślnie 14)
            
        Returns:
            Wartość ATR
        """
        if len(closes) < period + 1:
            if len(highs) > 0 and len(lows) > 0:
                return float(np.mean([h - l for h, l in zip(highs[-period:], lows[-period:])]))
            return 0.0
        
        highs_array = np.array(highs)
        lows_array = np.array(lows)
        closes_array = np.array(closes)
        
        # True Range
        tr1 = highs_array[1:] - lows_array[1:]
        tr2 = np.abs(highs_array[1:] - closes_array[:-1])
        tr3 = np.abs(lows_array[1:] - closes_array[:-1])
        
        true_range = np.maximum(tr1, np.maximum(tr2, tr3))
        
        # ATR = EMA of True Range (Wilder's smoothing)
        atr = np.mean(true_range[:period])
        for tr in true_range[period:]:
            atr = (atr * (period - 1) + tr) / period
        
        return float(atr)
    
    # =========================================================================
    # POMOCNICZE
    # =========================================================================
    
    @staticmethod
    def calculate_all_indicators(closes: List[float], highs: List[float],
                                  lows: List[float], volumes: List[float],
                                  rsi_period: int = 2,
                                  ema_fast: int = 8, ema_slow: int = 21, ema_trend: int = 50,
                                  macd_fast: int = 8, macd_slow: int = 17, macd_signal: int = 9,
                                  volume_period: int = 20,
                                  atr_period: int = 14) -> Dict[str, Any]:
        """
        Oblicz wszystkie wskaźniki naraz
        
        Returns:
            Dict ze wszystkimi wskaźnikami
        """
        current_price = closes[-1] if closes else 0.0
        
        return {
            'rsi': ExtendedIndicators.calculate_rsi(closes, rsi_period),
            'ema': ExtendedIndicators.analyze_ema(closes, current_price, ema_fast, ema_slow, ema_trend),
            'macd': ExtendedIndicators.calculate_macd(closes, macd_fast, macd_slow, macd_signal),
            'volume': ExtendedIndicators.analyze_volume(volumes, volume_period),
            'atr': ExtendedIndicators.calculate_atr(highs, lows, closes, atr_period),
            'current_price': current_price
        }
